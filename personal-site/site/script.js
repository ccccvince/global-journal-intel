(() => {
  const root = document.documentElement;
  const toggle = document.querySelector(".theme-toggle");
  const themeIcon = document.querySelector(".theme-icon");
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");
  const storedTheme = localStorage.getItem("phd-theme");

  function applyTheme(theme) {
    const isDark = theme === "dark";
    root.dataset.theme = isDark ? "dark" : "light";
    if (toggle) {
      toggle.setAttribute("aria-pressed", String(isDark));
      toggle.setAttribute("aria-label", isDark ? "切换浅色模式" : "切换深色模式");
    }
    if (themeIcon) {
      themeIcon.textContent = isDark ? "☀" : "◐";
    }
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", isDark ? "#141518" : "#f6f4ef");
  }

  applyTheme(storedTheme || (prefersDark.matches ? "dark" : "light"));

  toggle?.addEventListener("click", () => {
    const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem("phd-theme", nextTheme);
    applyTheme(nextTheme);
  });

  prefersDark.addEventListener("change", (event) => {
    if (!localStorage.getItem("phd-theme")) {
      applyTheme(event.matches ? "dark" : "light");
    }
  });

  const year = document.querySelector("#year");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }

  const navLinks = [...document.querySelectorAll(".nav a")];
  const sections = navLinks
    .map((link) => document.querySelector(link.getAttribute("href")))
    .filter(Boolean);

  if ("IntersectionObserver" in window && sections.length) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          navLinks.forEach((link) => {
            link.classList.toggle("is-active", link.getAttribute("href") === `#${entry.target.id}`);
          });
        });
      },
      { rootMargin: "-20% 0px -65% 0px", threshold: 0 }
    );

    sections.forEach((section) => observer.observe(section));
  }
})();
