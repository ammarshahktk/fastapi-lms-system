const API_URL = "http://127.0.0.1:8000";

function getToken() {
  return localStorage.getItem("token");
}

function getRole() {
  return localStorage.getItem("role");
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem("role");
  window.location.href = "index.html";
}

function checkAuth(requiredRole) {
  const token = getToken();
  const role = getRole();
  if (!token || role !== requiredRole) {
    window.location.href = "index.html";
  }
}

async function apiRequest(endpoint, method = "GET", body = null, isFormData = false) {
  const headers = {
    "Authorization": `Bearer ${getToken()}`
  };

  if (body && !isFormData) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_URL}${endpoint}`, {
    method,
    headers,
    body: body ? (isFormData ? body : JSON.stringify(body)) : null
  });

  if (res.status === 401) {
    const errData = await res.json().catch(() => ({}));
    if (errData.detail === "Could not validate credentials") {
      logout();
      return;
    }
  }

  const data = await res.json();
  if (!res.ok) {
    const msg = Array.isArray(data.detail)
      ? data.detail.map(e => `${e.loc.slice(1).join(".")}: ${e.msg}`).join(", ")
      : (data.detail || "Something went wrong");
    throw new Error(msg);
  }
  return data;
}

function showToast(message, isError = false) {
  const toast = document.createElement("div");
  toast.className = `fixed bottom-5 right-5 px-5 py-3 rounded-xl shadow-lg text-white font-medium text-sm transition-all z-50 ${
    isError ? "bg-rose-600" : "bg-emerald-600"
  }`;
  toast.innerText = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 3500);
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('input[type="password"]').forEach((input) => {
    const wrapper = document.createElement("div");
    wrapper.className = "relative w-full";
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);

    input.classList.add("pr-10", "w-full");

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.title = "Show / Hide Password";
    toggleBtn.className =
      "absolute inset-y-0 right-0 flex items-center pr-3 text-slate-400 hover:text-slate-600 focus:outline-none";

    const eyeOpenSVG = `
      <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
      </svg>`;

    const eyeClosedSVG = `
      <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.542-7a9.97 9.97 0 012.223-3.592M6.7 6.7A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.542 7a9.978 9.978 0 01-4.132 5.411M15 12a3 3 0 00-3-3m0 0a2.99 2.99 0 00-2.121.879M3 3l18 18" />
      </svg>`;

    toggleBtn.innerHTML = eyeOpenSVG;

    toggleBtn.addEventListener("click", () => {
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      toggleBtn.innerHTML = isHidden ? eyeClosedSVG : eyeOpenSVG;
    });

    wrapper.appendChild(toggleBtn);
  });
});