const $ = (id) => document.getElementById(id);
const select = $("account");
const { account, started } = await messenger.storage.local.get({ account: "", started: false });
const accounts = (await messenger.accounts.list()).filter((a) => a.type === "imap");

select.add(new Option("the default account", ""));
for (const { id, name } of accounts) select.add(new Option(name, id));
if (account && !accounts.some((a) => a.id === account)) {
  select.add(new Option("an account that was removed (not syncing)", account));
}
select.value = account;
select.addEventListener("change", () => messenger.storage.local.set({ account: select.value }));

function show(isStarted) {
  $("no-account").hidden = accounts.length > 0;
  $("not-started").hidden = isStarted || !accounts.length;
  $("started").hidden = !isStarted;
}
$("start").addEventListener("click", async () => {
  await messenger.storage.local.set({ started: true });
  show(true);
});
show(started);
document.body.dataset.ready = "true";
