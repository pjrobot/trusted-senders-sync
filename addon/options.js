const select = document.getElementById("account");
const { account } = await messenger.storage.local.get({ account: "" });
const accounts = (await messenger.accounts.list()).filter((a) => a.type === "imap");

select.add(new Option("the default account", ""));
for (const { id, name } of accounts) select.add(new Option(name, id));
if (account && !accounts.some((a) => a.id === account)) {
  select.add(new Option("an account that was removed (not syncing)", account));
}
select.value = account;
select.addEventListener("change", () => messenger.storage.local.set({ account: select.value }));
