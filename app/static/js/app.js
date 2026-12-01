// Small progressive enhancements. The app works without JavaScript —
// all validation and data handling happen on the Flask server.
document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.getElementById("sidebar");
  document.querySelectorAll("[data-sidebar-toggle]").forEach((btn) =>
    btn.addEventListener("click", () => sidebar.classList.toggle("open")));
  document.querySelectorAll("[data-sidebar-close]").forEach((el) =>
    el.addEventListener("click", () => sidebar.classList.remove("open")));

  // Auto-hide success/info flash messages after 5 seconds.
  document.querySelectorAll(".toast-stack .alert-success, .toast-stack .alert-info").forEach((alert) =>
    setTimeout(() => bootstrap.Alert.getOrCreateInstance(alert).close(), 5000));
});
