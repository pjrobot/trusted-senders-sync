"use strict";

const { MailServices } = ChromeUtils.importESModule("resource:///modules/MailServices.sys.mjs");

// Thunderbird keeps "allow remote content from <sender>" as an "image" permission on this
// made-up address (chrome/messenger/content/messenger/msgHdrView.js, MAILURI_BASE in
// preferences/permissions.js).
const BASE = "chrome://messenger/content/email=";
const TYPE = "image";

function principalFor(email) {
  return Services.scriptSecurityManager.createContentPrincipal(Services.io.newURI(BASE + email), {});
}

function senderOf(permission) {
  const { origin } = permission.principal;
  return permission.type === TYPE && origin.startsWith(BASE) ? origin.slice(BASE.length) : null;
}

function finished(start) {
  return new Promise((resolve, reject) => {
    start({
      QueryInterface: ChromeUtils.generateQI(["nsIUrlListener"]),
      OnStartRunningUrl() {},
      OnStopRunningUrl(_url, status) {
        if (Components.isSuccessCode(status)) resolve();
        else reject(new ExtensionUtils.ExtensionError(`mail server error 0x${status.toString(16)}`));
      },
    });
  });
}

this.trustedSenders = class extends ExtensionCommon.ExtensionAPI {
  getAPI(context) {
    return {
      trustedSenders: {
        async list() {
          return Services.perms.all
            .filter((p) => p.capability === Services.perms.ALLOW_ACTION)
            .map((p) => ({ email: senderOf(p), at: p.modificationTime }))
            .filter(({ email }) => email !== null);
        },
        async refreshFolder(accountId, name) {
          const root = MailServices.accounts.getAccount(accountId).incomingServer.rootFolder;
          await finished((listener) => MailServices.imap.discoverAllFolders(root, listener, null));
          const folder = root.subFolders.find((f) => f.name === name);
          if (folder) {
            folder.QueryInterface(Ci.nsIMsgImapMailFolder);
            await finished((listener) => folder.updateFolderWithListener(null, listener));
          }
        },
        async add(email) {
          Services.perms.addFromPrincipal(principalFor(email), TYPE, Services.perms.ALLOW_ACTION);
        },
        async remove(email) {
          Services.perms.removeFromPrincipal(principalFor(email), TYPE);
        },
        onChanged: new ExtensionCommon.EventManager({
          context,
          name: "trustedSenders.onChanged",
          register(fire) {
            const observer = {
              observe(subject, _topic, action) {
                if (action === "cleared") {
                  fire.async(null, false);
                  return;
                }
                const permission = subject.QueryInterface(Ci.nsIPermission);
                const email = senderOf(permission);
                if (email !== null) {
                  fire.async(email, action !== "deleted" && permission.capability === Services.perms.ALLOW_ACTION);
                }
              },
            };
            Services.obs.addObserver(observer, "perm-changed");
            return () => Services.obs.removeObserver(observer, "perm-changed");
          },
        }).api(),
      },
    };
  }
};
