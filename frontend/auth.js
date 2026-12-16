/* Session token stays in an HttpOnly cookie. Only the CSRF token is held in memory. */
(() => {
    const originalFetch = window.fetch.bind(window);
    const auth = {user: null, csrf: null};
    auth.canOperate = () => auth.user && ["admin", "operator"].includes(auth.user.role);
    auth.ready = originalFetch("/auth/me", {cache: "no-store", credentials: "same-origin"})
        .then(async response => {
            if (response.status === 401) {
                window.location.replace("/login");
                return null;
            }
            if (!response.ok) throw new Error("Không kiểm tra được phiên đăng nhập.");
            const data = await response.json();
            auth.user = data.user;
            auth.csrf = data.csrf_token;
            document.getElementById("signed-in-user").textContent = data.user.username + " · " + data.user.role;
            window.dispatchEvent(new Event("auth-ready"));
            return data.user;
        }).catch(() => {
            document.getElementById("account-message").textContent = "Không kiểm tra được phiên đăng nhập. Tải lại trang để thử lại.";
            return null;
        });
    window.UAVAuth = auth;
    window.fetch = async (input, options = {}) => {
        const url = new URL(typeof input === "string" ? input : input.url, window.location.href);
        if (url.origin !== window.location.origin) return originalFetch(input, options);
        if (!await auth.ready) throw new Error("Phiên đăng nhập chưa sẵn sàng.");
        const method = (options.method || input.method || "GET").toUpperCase();
        const headers = new Headers(options.headers || input.headers || {});
        if (!["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRF-Token", auth.csrf);
        const response = await originalFetch(input, {...options, headers, credentials: "same-origin"});
        if (response.status === 401) window.location.replace("/login");
        return response;
    };
    document.getElementById("logout-btn").addEventListener("click", async () => {
        const button = document.getElementById("logout-btn");
        button.disabled = true;
        try {
            if (typeof hideVideo === "function") hideVideo();
            const response = await fetch("/auth/logout", {method: "POST"});
            if (!response.ok) throw new Error();
            window.location.replace("/login");
        } catch (_) {
            document.getElementById("account-message").textContent = "Chưa đăng xuất được. Vui lòng thử lại.";
        } finally {
            button.disabled = false;
        }
    });
    const dialog = document.getElementById("password-dialog");
    document.getElementById("password-open").addEventListener("click", () => dialog.showModal());
    document.getElementById("password-close").addEventListener("click", () => dialog.close());
    document.getElementById("password-form").addEventListener("submit", async event => {
        event.preventDefault();
        const message = document.getElementById("password-message");
        const next = document.getElementById("new-password").value;
        if (next !== document.getElementById("confirm-password").value) {
            message.textContent = "Mật khẩu nhập lại chưa khớp.";
            return;
        }
        const button = document.getElementById("password-submit");
        button.disabled = true;
        try {
            const response = await fetch("/auth/password", {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({current_password: document.getElementById("current-password").value, new_password: next})
            });
            if (!response.ok) throw new Error();
            event.target.reset();
            window.location.replace("/login");
        } catch (_) {
            message.textContent = "Không đổi được mật khẩu. Kiểm tra mật khẩu hiện tại và yêu cầu 12–128 ký tự.";
        } finally {
            button.disabled = false;
        }
    });
})();
