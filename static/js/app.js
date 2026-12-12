// Small helpers used on every page.
// Each one looks for a "data-..." attribute in the HTML.

// ---------- 1. Pop-up messages (toasts) close by themselves after 5 seconds ----------
document.querySelectorAll('.app-toast').forEach(function (toast) {
  function hide() {
    toast.classList.add('hiding');
    setTimeout(function () { toast.remove(); }, 300);
  }
  toast.querySelector('[data-close-toast]').addEventListener('click', hide);
  setTimeout(hide, 5000);
});


// ---------- 2. "Are you sure?" dialog ----------
// Any form with data-confirm="message" asks first, e.g.
//   <form method="POST" data-confirm="Delete this course?">
const confirmModalElement = document.getElementById('confirm-modal');
const confirmModal = new bootstrap.Modal(confirmModalElement);
let formWaitingForConfirm = null;

document.addEventListener('submit', function (event) {
  const form = event.target;
  if (form.dataset.confirm && form.dataset.confirmed !== 'yes') {
    event.preventDefault();  // stop for now, ask first
    formWaitingForConfirm = form;
    document.getElementById('confirm-message').textContent = form.dataset.confirm;
    confirmModal.show();
  }
}, true);

document.getElementById('confirm-yes').addEventListener('click', function () {
  if (formWaitingForConfirm) {
    formWaitingForConfirm.dataset.confirmed = 'yes';
    confirmModal.hide();
    formWaitingForConfirm.requestSubmit();  // send the form for real
  }
});


// ---------- 3. Show "Saving..." on the button and stop double clicks ----------
document.addEventListener('submit', function (event) {
  const form = event.target;
  if (event.defaultPrevented || form.method.toLowerCase() !== 'post') {
    return;
  }
  const button = form.querySelector('button[type=submit], button:not([type])');
  if (button && !button.disabled) {
    button.dataset.originalText = button.innerHTML;
    button.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Saving...';
    // Disable a moment later so the browser still sends the form
    setTimeout(function () { button.disabled = true; }, 0);
  }
});

// When the user comes back with the Back button, enable the buttons again
window.addEventListener('pageshow', function () {
  document.querySelectorAll('button[data-original-text]').forEach(function (button) {
    button.disabled = false;
    button.innerHTML = button.dataset.originalText;
  });
});


// ---------- 4. Show / hide password (the eye button next to a password box) ----------
document.querySelectorAll('[data-toggle-password]').forEach(function (button) {
  button.addEventListener('click', function () {
    const input = button.parentElement.querySelector('input');
    const icon = button.querySelector('i');
    if (input.type === 'password') {
      input.type = 'text';
      icon.className = 'bi bi-eye-slash';
    } else {
      input.type = 'password';
      icon.className = 'bi bi-eye';
    }
  });
});


// ---------- 5. Dropdowns with data-autosubmit send their form right away ----------
document.querySelectorAll('[data-autosubmit]').forEach(function (select) {
  select.addEventListener('change', function () { select.form.submit(); });
});
