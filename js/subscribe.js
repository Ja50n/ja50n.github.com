(() => {
  const input = document.getElementById('feed-address');
  const button = document.getElementById('copy-feed');
  const label = button.querySelector('span');
  const status = document.getElementById('feed-status');
  const hint = status.textContent;
  const action = label.textContent;
  let timer;

  button.hidden = false;
  input.addEventListener('click', () => input.select());
  button.addEventListener('click', async () => {
    clearTimeout(timer);
    let copied = false;
    try {
      await navigator.clipboard.writeText(input.value);
      copied = true;
    } catch {
      input.focus();
      input.select();
      try {
        copied = document.execCommand('copy');
      } catch {
        // Leave the address selected for manual copying.
      }
    }
    label.textContent = copied ? '已复制' : action;
    status.textContent = copied ? '订阅地址已复制，粘贴到阅读器即可添加订阅。' : '已选中订阅地址，请长按或按 Ctrl+C（Mac 上按 ⌘C）复制。';
    if (copied) {
      timer = setTimeout(() => {
        label.textContent = action;
        status.textContent = hint;
      }, 3200);
    }
  });
})();
