"use strict";
// Test only: what a person would do. Trusting uses the calls Thunderbird's own menu makes.
this.driver = class extends ExtensionCommon.ExtensionAPI {
  getAPI() {
    return {
      driver: {
        async nativeSet(email, trusted) {
          try {
            const { RemoteContentUtils } = ChromeUtils.importESModule(
              "moz-src:///comm/mail/modules/RemoteContentUtils.sys.mjs");
            email = RemoteContentUtils.normalizeSenderAddress(email);
          } catch {
            // Thunderbird 162 stores the address as written.
          }
          const uri = Services.io.newURI("chrome://messenger/content/email=" + email);
          const principal = Services.scriptSecurityManager.createContentPrincipal(uri, {});
          if (trusted) Services.perms.addFromPrincipal(principal, "image", Services.perms.ALLOW_ACTION);
          else Services.perms.removeFromPrincipal(principal, "image");
        },
        async setPassword(password) {
          const { MailServices } = ChromeUtils.importESModule("resource:///modules/MailServices.sys.mjs");
          for (const server of MailServices.accounts.allServers) if (server.type === "imap") server.password = password;
        },
        async quit() {
          Services.tm.dispatchToMainThread(() => Services.startup.quit(Ci.nsIAppStartup.eForceQuit));
        },
      },
    };
  }
};
