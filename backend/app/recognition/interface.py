"""Framework-independent recognition engine interface and runtime descriptors.

No web framework (FastAPI, Starlette) imports are permitted in this package.
"""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from app.recognition.contract import (
    CONTRACT_VERSION,
    FEATURE_SCHEMA_ID,
    ContractValidationError,
    InputType,
    RecognitionRequestContract,
    RecognitionResponseContract,
    RuntimeId,
)


class EngineDescriptor(BaseModel):
    """Immutable capabilities descriptor for one recognition engine adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    engine_id: str = Field(alias="engineId")
    engine_version: str = Field(alias="engineVersion")
    engine_family: str = Field(alias="engineFamily")
    engine_type: str = Field(alias="engineType")
    runtime_id: RuntimeId = Field(alias="runtimeId")
    supported_schemas: tuple[str, ...] = Field(alias="supportedSchemas")
    supported_contract_versions: tuple[str, ...] = Field(alias="supportedContractVersions")
    supported_input_types: tuple[InputType, ...] = Field(alias="supportedInputTypes")
    trained: bool
    calibrated: bool
    usable: bool
    vocabulary_size: int = Field(alias="vocabularySize")
    requires_human_confirmation: bool = Field(default=True, alias="requiresHumanConfirmation")


class RuntimeAdapterDescriptor(BaseModel):
    """Compatibility descriptor for current and future execution runtimes.

    Allows future runtimes (TypeScript browser evaluator, ONNX Runtime, Android
    local runtime) to declare contract and feature-schema compatibility cleanly
    without implementing model export or external SDK runtimes in Mission 01.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    runtime_id: RuntimeId = Field(alias="runtimeId")
    language: str
    execution_mode: Literal["in_process", "planned_descriptor"] = Field(alias="executionMode")
    status: Literal["active", "planned"]
    supported_schemas: tuple[str, ...] = Field(alias="supportedSchemas")
    contract_version: str = Field(default=CONTRACT_VERSION, alias="contractVersion")
    notes: str


def default_runtime_descriptors() -> tuple[RuntimeAdapterDescriptor, ...]:
    """Return canonical descriptors for supported and planned Signary runtimes."""
    return (
        RuntimeAdapterDescriptor(
            runtimeId="python_server",
            language="python",
            executionMode="in_process",
            status="active",
            supportedSchemas=(FEATURE_SCHEMA_ID,),
            contractVersion=CONTRACT_VERSION,
            notes="Active backend Python runtime hosting LandmarkCoreAdapter.",
        ),
        RuntimeAdapterDescriptor(
            runtimeId="typescript_browser",
            language="typescript",
            executionMode="planned_descriptor",
            status="planned",
            supportedSchemas=(FEATURE_SCHEMA_ID,),
            contractVersion=CONTRACT_VERSION,
            notes="Descriptor slot for browser-side TypeScript rule or offline inference adapter.",
        ),
        RuntimeAdapterDescriptor(
            runtimeId="onnx_runtime",
            language="onnx",
            executionMode="planned_descriptor",
            status="planned",
            supportedSchemas=(FEATURE_SCHEMA_ID,),
            contractVersion=CONTRACT_VERSION,
            notes="Descriptor slot for future ONNX Runtime static/temporal execution (no ONNX model export in Mission 01).",
        ),
        RuntimeAdapterDescriptor(
            runtimeId="android_local",
            language="kotlin",
            executionMode="planned_descriptor",
            status="planned",
            supportedSchemas=(FEATURE_SCHEMA_ID,),
            contractVersion=CONTRACT_VERSION,
            notes="Descriptor slot for future Android on-device recognition adapter.",
        ),
    )


@runtime_checkable
class RecognitionEngineInterface(Protocol):
    """Stable interface implemented by all recognition engine adapters."""

    @property
    def descriptor(self) -> EngineDescriptor:
        """Static metadata describing this engine and its supported schemas."""
        ...

    def supports_schema(
        self,
        feature_schema_id: str,
        contract_version: str = CONTRACT_VERSION,
    ) -> bool:
        """Return whether this engine supports the requested schema and contract."""
        ...

    def validate_request(self, request: RecognitionRequestContract) -> None:
        """Validate engine-specific compatibility for a contract request."""
        ...

    def predict(self, request: RecognitionRequestContract) -> RecognitionResponseContract:
        """Execute recognition and return a strict versioned response."""
        ...


class RecognitionEngineRegistry:
    """In-memory engine & runtime compatibility registry (framework-independent)."""

    def __init__(
        self,
        runtimes: tuple[RuntimeAdapterDescriptor, ...] | None = None,
    ) -> None:
        self._engines: dict[str, RecognitionEngineInterface] = {}
        self._aliases: dict[str, str] = {}
        self._runtimes: dict[RuntimeId, RuntimeAdapterDescriptor] = {
            r.runtime_id: r for r in (runtimes or default_runtime_descriptors())
        }

    def register_engine(
        self,
        engine: RecognitionEngineInterface,
        *,
        aliases: tuple[str, ...] = (),
    ) -> None:
        desc = engine.descriptor
        self._engines[desc.engine_id] = engine
        self._aliases[desc.engine_id] = desc.engine_id
        self._aliases[desc.engine_family] = desc.engine_id
        for alias in aliases:
            self._aliases[alias] = desc.engine_id

    def register_runtime(self, runtime: RuntimeAdapterDescriptor) -> None:
        self._runtimes[runtime.runtime_id] = runtime

    def resolve_engine(self, engine_or_family: str) -> RecognitionEngineInterface:
        canonical_id = self._aliases.get(engine_or_family, engine_or_family)
        engine = self._engines.get(canonical_id)
        if engine is None:
            raise ContractValidationError(
                "unsupported_engine",
                f"Engine '{engine_or_family}' is not registered. Available: {sorted(self._engines)}.",
            )
        return engine

    def has_engine(self, engine_or_family: str) -> bool:
        canonical_id = self._aliases.get(engine_or_family, engine_or_family)
        return canonical_id in self._engines

    def list_engines(self) -> list[EngineDescriptor]:
        return [engine.descriptor for engine in self._engines.values()]

    def list_runtimes(self) -> list[RuntimeAdapterDescriptor]:
        return list(self._runtimes.values())

    def predict(self, request: RecognitionRequestContract) -> RecognitionResponseContract:
        runtime_desc = self._runtimes.get(request.runtime_id)
        if runtime_desc is None:
            raise ContractValidationError(
                "unsupported_runtime",
                f"Runtime '{request.runtime_id}' is not registered.",
            )
        if runtime_desc.status != "active":
            raise ContractValidationError(
                "unsupported_runtime",
                f"Runtime '{request.runtime_id}' has status '{runtime_desc.status}' and is not executable in this process.",
            )
        engine = self.resolve_engine(request.requested_engine)
        if request.runtime_id != engine.descriptor.runtime_id:
            raise ContractValidationError(
                "unsupported_runtime",
                f"Engine '{engine.descriptor.engine_id}' executes on runtime "
                f"'{engine.descriptor.runtime_id}', not '{request.runtime_id}'.",
            )
        if (
            request.requested_model_id is not None
            and request.requested_model_id != engine.descriptor.engine_id
        ):
            raise ContractValidationError(
                "unsupported_engine",
                f"Requested modelId '{request.requested_model_id}' does not match "
                f"active engine '{engine.descriptor.engine_id}'.",
            )
        if not engine.supports_schema(request.feature_schema_id, request.contract_version):
            raise ContractValidationError(
                "incompatible_feature_schema",
                f"Engine '{engine.descriptor.engine_id}' does not support schema "
                f"'{request.feature_schema_id}' under contract '{request.contract_version}'.",
            )
        engine.validate_request(request)
        return engine.predict(request)
