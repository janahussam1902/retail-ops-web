import { HttpError } from "./api.js";
import { describeLoginFailure } from "./errors.js";
import { el, showFailure, showNotice, whileBusy } from "./ui.js";

export function wireSignIn(api, onSignedIn) {
  async function signIn() {
    showFailure(el("signInError"), null);
    let identity;
    try {
      identity = await api.login(el("email").value.trim(), el("password").value);
    } catch (error) {
      if (!(error instanceof HttpError)) {
        throw error;
      }
      showFailure(el("signInError"), describeLoginFailure(error));
      return;
    }
    el("password").value = "";
    showNotice(null);
    await onSignedIn(identity);
  }

  el("signInForm").addEventListener("submit", (event) => {
    event.preventDefault();
    whileBusy(el("signInSubmit"), signIn);
  });
}
