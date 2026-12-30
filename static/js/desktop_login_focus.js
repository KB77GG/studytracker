// The optional QR controller hides the button that opened the panel.
document.getElementById('qrLogin').addEventListener('click', event => {
  if (event.target.id === 'qrLoginToggle') document.getElementById('qrLoginRefresh').focus();
  if (event.target.id === 'qrLoginBack') document.getElementById('username').focus();
});
