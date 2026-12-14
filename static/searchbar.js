document.addEventListener("DOMContentLoaded", () => {
  const header = document.getElementById("siteHeader");
  const navToggle = document.getElementById("navToggle");
  const mobileDrawer = document.getElementById("mobileDrawer");

  const syncScrollHeader = () => {
    if (!header) return;
    if (window.scrollY > 12) {
      header.classList.add("is-scrolled");
    } else {
      header.classList.remove("is-scrolled");
    }
  };

  syncScrollHeader();
  window.addEventListener("scroll", syncScrollHeader, { passive: true });

  if (navToggle && mobileDrawer) {
    navToggle.addEventListener("click", () => {
      const open = mobileDrawer.classList.toggle("is-open");
      navToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  const personBio = document.getElementById("personBio");
  const personBioHint = document.getElementById("personBioHint");
  if (personBio) {
    const mobileQuery = window.matchMedia("(max-width: 820px)");

    const syncBioState = () => {
      if (!mobileQuery.matches) {
        personBio.classList.remove("is-expanded");
        personBio.removeAttribute("role");
        personBio.removeAttribute("tabindex");
        personBio.removeAttribute("aria-expanded");
        if (personBioHint) personBioHint.hidden = true;
        return;
      }

      const isExpanded = personBio.classList.contains("is-expanded");
      const isTruncated = isExpanded || personBio.scrollHeight > personBio.clientHeight + 2;

      if (isTruncated) {
        personBio.setAttribute("role", "button");
        personBio.setAttribute("tabindex", "0");
        personBio.setAttribute("aria-expanded", isExpanded ? "true" : "false");
        if (personBioHint) {
          personBioHint.hidden = false;
          personBioHint.textContent = isExpanded ? "Show less" : "Read full bio";
        }
      } else {
        personBio.removeAttribute("role");
        personBio.removeAttribute("tabindex");
        personBio.removeAttribute("aria-expanded");
        if (personBioHint) personBioHint.hidden = true;
      }
    };

    const toggleBio = () => {
      if (!mobileQuery.matches) return;
      personBio.classList.toggle("is-expanded");
      syncBioState();
    };

    personBio.addEventListener("click", toggleBio);
    personBio.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        toggleBio();
      }
    });
    if (personBioHint) {
      personBioHint.addEventListener("click", toggleBio);
    }

    syncBioState();
    mobileQuery.addEventListener("change", syncBioState);
    window.addEventListener("resize", syncBioState, { passive: true });
  }
});
