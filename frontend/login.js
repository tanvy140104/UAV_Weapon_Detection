"use strict";
const form = document.getElementById("login-form");
const loginButton = document.getElementById("login-button");
const loginMessage = document.getElementById("login-message");
fetch("/auth/me", {cache:"no-store",credentials:"same-origin"}).then(response => {
    if (response.ok) window.location.replace("/web/");
}).catch(() => {});
form.addEventListener("submit", async event => {
    event.preventDefault();
    loginButton.disabled = true;
    loginMessage.textContent = "Đang đăng nhập…";
    try {
        const response = await fetch("/auth/login", {
            method: "POST", headers: {"Content-Type": "application/json"}, cache: "no-store",
            credentials: "same-origin",
            body: JSON.stringify({username: document.getElementById("username").value.trim(),
                                  password: document.getElementById("password").value})
        });
        if (response.ok) {
            document.getElementById("password").value = "";
            window.location.replace("/web/");
            return;
        }
        loginMessage.textContent = response.status === 429
            ? "Đăng nhập quá nhiều lần. Vui lòng thử lại sau 15 phút."
            : response.status === 401 ? "Tên đăng nhập hoặc mật khẩu không đúng."
            : "Không thể đăng nhập. Vui lòng kiểm tra kết nối hoặc liên hệ quản trị viên.";
    } catch (_) {
        loginMessage.textContent = "Không kết nối được hệ thống. Vui lòng thử lại.";
    } finally {
        loginButton.disabled = false;
    }
});
