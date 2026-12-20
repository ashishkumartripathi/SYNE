use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use tauri::Manager;

const VAULT_FILENAME: &str = "identity_vault.dpapi";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultEnvelope {
    pub backend_url: String,
    pub refresh_token: String,
    pub session_id: String,
    pub user_id: String,
    pub user_email: String,
    pub display_name: String,
}

fn vault_file_path(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .app_local_data_dir()
        .map_err(|e| format!("Unable to locate local app data directory: {e}"))?;
    fs::create_dir_all(&dir).map_err(|e| format!("Failed creating app data directory: {e}"))?;
    Ok(dir.join(VAULT_FILENAME))
}

#[cfg(windows)]
mod dpapi {
    use std::ffi::c_void;
    use std::ptr;

    const CRYPTPROTECT_UI_FORBIDDEN: u32 = 0x1;
    const SIGNARY_ENTROPY: &[u8] = b"signary.windows.identity.vault.v1";

    #[repr(C)]
    struct DataBlob {
        cb_data: u32,
        pb_data: *mut u8,
    }

    #[link(name = "crypt32")]
    unsafe extern "system" {
        fn CryptProtectData(
            p_data_in: *const DataBlob,
            sz_data_descr: *const u16,
            p_optional_entropy: *const DataBlob,
            pv_reserved: *mut c_void,
            p_prompt_struct: *mut c_void,
            dw_flags: u32,
            p_data_out: *mut DataBlob,
        ) -> i32;

        fn CryptUnprotectData(
            p_data_in: *const DataBlob,
            ppsz_data_descr: *mut *mut u16,
            p_optional_entropy: *const DataBlob,
            pv_reserved: *mut c_void,
            p_prompt_struct: *mut c_void,
            dw_flags: u32,
            p_data_out: *mut DataBlob,
        ) -> i32;
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn LocalFree(h_mem: *mut c_void) -> *mut c_void;
    }

    fn zero_bytes(buf: &mut [u8]) {
        for b in buf.iter_mut() {
            unsafe { ptr::write_volatile(b, 0) };
        }
    }

    pub fn protect(plaintext: &[u8]) -> Result<Vec<u8>, String> {
        let mut input = plaintext.to_vec();
        let data_in = DataBlob {
            cb_data: u32::try_from(input.len()).map_err(|_| "Payload too large".to_string())?,
            pb_data: input.as_mut_ptr(),
        };
        let entropy = DataBlob {
            cb_data: SIGNARY_ENTROPY.len() as u32,
            pb_data: SIGNARY_ENTROPY.as_ptr() as *mut u8,
        };
        let mut data_out = DataBlob {
            cb_data: 0,
            pb_data: ptr::null_mut(),
        };

        let ok = unsafe {
            CryptProtectData(
                &data_in,
                ptr::null(),
                &entropy,
                ptr::null_mut(),
                ptr::null_mut(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut data_out,
            )
        };
        zero_bytes(&mut input);
        if ok == 0 || data_out.pb_data.is_null() {
            return Err("Windows DPAPI CryptProtectData failed.".to_string());
        }

        let mut protected = vec![0u8; data_out.cb_data as usize];
        unsafe {
            ptr::copy_nonoverlapping(data_out.pb_data, protected.as_mut_ptr(), protected.len());
            LocalFree(data_out.pb_data as *mut c_void);
        }
        Ok(protected)
    }

    pub fn unprotect(ciphertext: &[u8]) -> Result<Vec<u8>, String> {
        let mut input = ciphertext.to_vec();
        let data_in = DataBlob {
            cb_data: u32::try_from(input.len()).map_err(|_| "Corrupted vault data".to_string())?,
            pb_data: input.as_mut_ptr(),
        };
        let entropy = DataBlob {
            cb_data: SIGNARY_ENTROPY.len() as u32,
            pb_data: SIGNARY_ENTROPY.as_ptr() as *mut u8,
        };
        let mut data_out = DataBlob {
            cb_data: 0,
            pb_data: ptr::null_mut(),
        };

        let ok = unsafe {
            CryptUnprotectData(
                &data_in,
                ptr::null_mut(),
                &entropy,
                ptr::null_mut(),
                ptr::null_mut(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut data_out,
            )
        };
        if ok == 0 || data_out.pb_data.is_null() {
            return Err("Windows DPAPI CryptUnprotectData failed.".to_string());
        }

        let mut out = vec![0u8; data_out.cb_data as usize];
        unsafe {
            ptr::copy_nonoverlapping(data_out.pb_data, out.as_mut_ptr(), out.len());
            zero_bytes(std::slice::from_raw_parts_mut(data_out.pb_data, out.len()));
            LocalFree(data_out.pb_data as *mut c_void);
        }
        Ok(out)
    }
}

#[cfg(not(windows))]
mod dpapi {
    pub fn protect(_plaintext: &[u8]) -> Result<Vec<u8>, String> {
        Err("Windows DPAPI vault is only supported on Windows builds.".to_string())
    }

    pub fn unprotect(_ciphertext: &[u8]) -> Result<Vec<u8>, String> {
        Err("Windows DPAPI vault is only supported on Windows builds.".to_string())
    }
}

fn write_vault_at_path(path: &PathBuf, envelope: &VaultEnvelope) -> Result<(), String> {
    let json = serde_json::to_vec(envelope).map_err(|e| format!("Serialize error: {e}"))?;
    let protected = dpapi::protect(&json)?;
    let tmp_path = path.with_extension("dpapi.tmp");
    fs::write(&tmp_path, &protected).map_err(|e| format!("Failed writing credential vault: {e}"))?;
    if path.exists() {
        let _ = fs::remove_file(path);
    }
    fs::rename(&tmp_path, path).map_err(|e| format!("Failed sealing credential vault: {e}"))?;
    Ok(())
}

fn read_vault_at_path(path: &PathBuf) -> Result<Option<VaultEnvelope>, String> {
    if !path.exists() {
        return Ok(None);
    }
    let encrypted = fs::read(path).map_err(|e| format!("Failed reading credential vault: {e}"))?;
    if encrypted.is_empty() {
        return Ok(None);
    }
    let plain = match dpapi::unprotect(&encrypted) {
        Ok(p) => p,
        Err(_) => return Ok(None),
    };
    let parsed: VaultEnvelope = serde_json::from_slice(&plain).map_err(|e| format!("Corrupt vault JSON: {e}"))?;
    Ok(Some(parsed))
}

fn clear_vault_at_path(path: &PathBuf) -> Result<(), String> {
    if path.exists() {
        if let Ok(meta) = fs::metadata(path) {
            let zeros = vec![0u8; meta.len() as usize];
            let _ = fs::write(path, zeros);
        }
        fs::remove_file(path).map_err(|e| format!("Failed removing credential vault: {e}"))?;
    }
    Ok(())
}

#[tauri::command]
fn auth_store_vault(app: tauri::AppHandle, envelope: VaultEnvelope) -> Result<(), String> {
    let path = vault_file_path(&app)?;
    write_vault_at_path(&path, &envelope)
}

#[tauri::command]
fn auth_load_vault(app: tauri::AppHandle) -> Result<Option<VaultEnvelope>, String> {
    let path = vault_file_path(&app)?;
    read_vault_at_path(&path)
}

#[tauri::command]
fn auth_clear_vault(app: tauri::AppHandle) -> Result<(), String> {
    let path = vault_file_path(&app)?;
    clear_vault_at_path(&path)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            auth_store_vault,
            auth_load_vault,
            auth_clear_vault
        ])
        .run(tauri::generate_context!())
        .expect("error while running Signary desktop application");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[cfg(windows)]
    fn dpapi_vault_roundtrip_and_tamper_rejection() {
        let dir = std::env::temp_dir().join(format!("signary_dpapi_test_{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let path = dir.join(VAULT_FILENAME);

        let sample = VaultEnvelope {
            backend_url: "http://127.0.0.1:8000".to_string(),
            refresh_token: "opaque-refresh-secret-token-xyz".to_string(),
            session_id: "sess-win-1".to_string(),
            user_id: "user-1".to_string(),
            user_email: "alice@example.com".to_string(),
            display_name: "Alice Signer".to_string(),
        };

        write_vault_at_path(&path, &sample).unwrap();
        let raw_bytes = fs::read(&path).unwrap();
        assert!(
            !String::from_utf8_lossy(&raw_bytes).contains("opaque-refresh-secret-token-xyz"),
            "DPAPI vault on disk must never contain plaintext refresh token"
        );

        let loaded = read_vault_at_path(&path).unwrap().expect("expected decrypted envelope");
        assert_eq!(loaded.refresh_token, sample.refresh_token);
        assert_eq!(loaded.user_email, sample.user_email);

        // Tamper ciphertext -> fail-closed None instead of leaking corrupted secrets
        let mut tampered = raw_bytes.clone();
        tampered[raw_bytes.len() / 2] ^= 0xFF;
        fs::write(&path, tampered).unwrap();
        assert!(read_vault_at_path(&path).unwrap().is_none());

        clear_vault_at_path(&path).unwrap();
        assert!(!path.exists());
        let _ = fs::remove_dir_all(&dir);
    }
}
