(function () {
  "use strict";

  var form = document.getElementById("unlockForm");
  var passwordInput = document.getElementById("unlockPassword");
  var toggleButton = document.getElementById("togglePassword");
  var unlockButton = document.getElementById("unlockButton");
  var unlockLabel = document.getElementById("unlockLabel");
  var unlockSpinner = document.getElementById("unlockSpinner");
  var unlockError = document.getElementById("unlockError");
  var capsHint = document.getElementById("capsHint");

  if (!form || !passwordInput || !toggleButton || !unlockButton || !unlockError) {
    return;
  }

  var encoder = new TextEncoder();
  var decoder = new TextDecoder("utf-8", { fatal: true });
  var vaultPromise = null;
  var busy = false;
  var passwordVisible = false;

  function makeGateError(code, message) {
    var error = new Error(message);
    error.gateCode = code;
    return error;
  }

  function decodeBase64(value) {
    if (typeof value !== "string" || value.length === 0 || value.length % 4 !== 0 ||
        !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value)) {
      throw makeGateError("FORMAT_ERROR", "Invalid base64");
    }
    var binary = window.atob(value);
    var bytes = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return bytes;
  }

  function getAdditionalData(vault) {
    return encoder.encode([
      vault.format,
      "v" + vault.version,
      vault.kdf.name,
      vault.kdf.hash,
      String(vault.kdf.iterations),
      vault.kdf.salt,
      vault.cipher.name,
      String(vault.cipher.tagBits),
      vault.cipher.iv
    ].join("|"));
  }

  function validateVault(vault) {
    if (!vault || typeof vault !== "object" ||
        vault.format !== "jcomm-keygen-vault" || vault.version !== 1 ||
        !vault.kdf || !vault.cipher) {
      throw makeGateError("FORMAT_ERROR", "Unexpected vault format");
    }
    if (vault.kdf.name !== "PBKDF2" || vault.kdf.hash !== "SHA-256" ||
        !Number.isInteger(vault.kdf.iterations) ||
        vault.kdf.iterations < 100000 || vault.kdf.iterations > 5000000) {
      throw makeGateError("FORMAT_ERROR", "Unexpected KDF parameters");
    }
    if (vault.cipher.name !== "AES-GCM" || vault.cipher.tagBits !== 128) {
      throw makeGateError("FORMAT_ERROR", "Unexpected cipher parameters");
    }

    var salt = decodeBase64(vault.kdf.salt);
    var iv = decodeBase64(vault.cipher.iv);
    var ciphertext = decodeBase64(vault.ciphertext);
    if (salt.length !== 16 || iv.length !== 12 || ciphertext.length < 17) {
      throw makeGateError("FORMAT_ERROR", "Unexpected vault sizes");
    }

    return { salt: salt, iv: iv, ciphertext: ciphertext };
  }

  async function loadVault() {
    var response;
    try {
      response = await fetch("vault.json", { cache: "no-store" });
    } catch (error) {
      throw makeGateError("LOAD_ERROR", "Unable to fetch vault");
    }
    if (!response.ok) {
      throw makeGateError("LOAD_ERROR", "Unable to fetch vault");
    }

    var vault;
    try {
      vault = await response.json();
    } catch (error) {
      throw makeGateError("FORMAT_ERROR", "Invalid vault JSON");
    }

    var decoded = validateVault(vault);
    return { data: vault, salt: decoded.salt, iv: decoded.iv, ciphertext: decoded.ciphertext };
  }

  function getVault() {
    if (!vaultPromise) {
      vaultPromise = loadVault().catch(function (error) {
        vaultPromise = null;
        throw error;
      });
    }
    return vaultPromise;
  }

  function hideError() {
    unlockError.hidden = true;
    unlockError.textContent = "";
    passwordInput.removeAttribute("aria-invalid");
  }

  function showError(message) {
    unlockError.textContent = message;
    unlockError.hidden = false;
    passwordInput.setAttribute("aria-invalid", "true");
  }

  function setBusy(value) {
    busy = value;
    passwordInput.disabled = value;
    toggleButton.disabled = value;
    unlockButton.disabled = value;
    unlockButton.setAttribute("aria-busy", value ? "true" : "false");
    unlockLabel.textContent = value ? "正在解锁…" : "解锁";
    if (unlockSpinner) {
      unlockSpinner.hidden = !value;
    }
  }

  async function decryptHtml(password, loaded) {
    if (!window.crypto || !window.crypto.subtle) {
      throw makeGateError("UNSUPPORTED", "Web Crypto is unavailable");
    }

    var vault = loaded.data;
    var baseKey;
    var key;
    try {
      baseKey = await window.crypto.subtle.importKey(
        "raw",
        encoder.encode(password),
        "PBKDF2",
        false,
        ["deriveKey"]
      );
      key = await window.crypto.subtle.deriveKey(
        {
          name: "PBKDF2",
          salt: loaded.salt,
          iterations: vault.kdf.iterations,
          hash: "SHA-256"
        },
        baseKey,
        { name: "AES-GCM", length: 256 },
        false,
        ["decrypt"]
      );
    } catch (error) {
      throw makeGateError("UNSUPPORTED", "Unable to derive a decryption key");
    }

    var plainBuffer;
    try {
      plainBuffer = await window.crypto.subtle.decrypt(
        {
          name: "AES-GCM",
          iv: loaded.iv,
          additionalData: getAdditionalData(vault),
          tagLength: 128
        },
        key,
        loaded.ciphertext
      );
    } catch (error) {
      throw makeGateError("WRONG_PASSWORD", "Wrong password or corrupted ciphertext");
    }

    var html;
    try {
      html = decoder.decode(plainBuffer);
    } catch (error) {
      throw makeGateError("DATA_ERROR", "Decrypted payload is not valid UTF-8");
    }

    // Integrity is already guaranteed by AES-GCM. These checks are only a
    // sanity guard against mounting an unrelated payload by mistake.
    var trimmed = html.replace(/^\s+/, "");
    if (!/^<!doctype html>/i.test(trimmed) || html.indexOf('id="generateBtn"') === -1) {
      throw makeGateError("DATA_ERROR", "Decrypted payload is not the generator app");
    }
    return html;
  }

  function friendlyMessage(error) {
    var code = error && error.gateCode;
    if (code === "WRONG_PASSWORD") {
      return "密码不正确。";
    }
    if (code === "LOAD_ERROR") {
      return "加载失败，请重试。";
    }
    if (code === "UNSUPPORTED") {
      return "当前环境无法解锁，请使用 HTTPS 访问。";
    }
    if (code === "FORMAT_ERROR" || code === "DATA_ERROR") {
      return "数据异常，请重新生成。";
    }
    return "解锁失败，请重试。";
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    if (busy) {
      return;
    }

    var password = passwordInput.value;
    if (password.length === 0) {
      showError("请输入访问密码。");
      passwordInput.focus();
      return;
    }

    hideError();
    setBusy(true);

    try {
      var loaded = await getVault();
      var html = await decryptHtml(password, loaded);
      passwordInput.value = "";
      document.open();
      document.write(html);
      document.close();
    } catch (error) {
      setBusy(false);
      showError(friendlyMessage(error));
      passwordInput.focus();
      passwordInput.select();
    }
  });

  passwordInput.addEventListener("input", function () {
    if (!unlockError.hidden) {
      hideError();
    }
  });

  toggleButton.addEventListener("click", function () {
    passwordVisible = !passwordVisible;
    passwordInput.type = passwordVisible ? "text" : "password";
    toggleButton.setAttribute("aria-pressed", passwordVisible ? "true" : "false");
    var label = passwordVisible ? "隐藏密码" : "显示密码";
    toggleButton.setAttribute("aria-label", label);
    toggleButton.title = label;
    passwordInput.focus();
    var length = passwordInput.value.length;
    try {
      passwordInput.setSelectionRange(length, length);
    } catch (error) {
      // Selection is unavailable for some temporary input types.
    }
  });

  function updateCapsState(event) {
    if (capsHint && typeof event.getModifierState === "function") {
      capsHint.hidden = !event.getModifierState("CapsLock");
    }
  }

  passwordInput.addEventListener("keydown", updateCapsState);
  passwordInput.addEventListener("keyup", updateCapsState);
  passwordInput.addEventListener("blur", function () {
    if (capsHint) {
      capsHint.hidden = true;
    }
  });

  // Fetch the vault in the background so the first submit feels immediate.
  getVault().catch(function () {
    // The failure is surfaced only when the user submits, with a retry.
  });

  window.setTimeout(function () {
    if (!passwordInput.disabled) {
      passwordInput.focus();
    }
  }, 0);
})();
