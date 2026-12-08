// El frontend NO valida reglas de negocio: solo evita envíos vacíos por UX.
// Toda validación real (formato, existencia, bloqueo por intentos) ocurre en el backend.
document.getElementById("form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("error-msg");
  errorEl.textContent = "";

  const username = document.getElementById("username").value;
  const password = document.getElementById("password").value;

  try {
    const resp = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include", // envía/recibe cookies HttpOnly
      body: JSON.stringify({ username, password }),
    });

    if (resp.ok) {
      window.location.href = "/dashboard.html";
      return;
    }

    if (resp.status === 429) {
      errorEl.textContent = "Demasiados intentos. Cuenta bloqueada temporalmente.";
    } else {
      errorEl.textContent = "Usuario o contraseña incorrectos.";
    }
  } catch (err) {
    errorEl.textContent = "No se pudo conectar con el servidor.";
  }
});
