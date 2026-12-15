const menu = document.getElementById("site-menu");
const menuButton = document.querySelector('[aria-controls="site-menu"]');
if (menuButton && typeof menu?.showModal === "function") {
  menuButton.hidden = false;
  menuButton.closest("header").classList.add("has-menu");
  menuButton.addEventListener("click", () => {
    menu.showModal();
    menu.scrollTop = 0;
    menuButton.setAttribute("aria-expanded", "true");
  });
  menu.addEventListener("click", (event) => {
    if (event.target === menu || event.target.closest(".menu-button, a")) menu.close();
  });
  menu.addEventListener("submit", () => menu.close());
  menu.addEventListener("close", () => {
    if (menu.open) return;
    menuButton.setAttribute("aria-expanded", "false");
    menuButton.focus({ preventScroll: true });
  });
}

for (const gallery of document.querySelectorAll("[data-gallery]")) {
  const controls = gallery.querySelector("[data-photo-controls]");
  if (!controls) continue;
  const buttons = [...controls.querySelectorAll("button")];
  const slides = [...gallery.querySelectorAll("[data-slide]")];
  controls.hidden = false;
  for (const [index, button] of buttons.entries()) {
    button.addEventListener("click", () => {
      for (const [position, slide] of slides.entries()) {
        const selected = index === position;
        slide.hidden = !selected;
        buttons[position].setAttribute("aria-pressed", String(selected));
      }
    });
  }
}

const filters = document.querySelector("[data-responsive-filters]");
if (filters) {
  const narrowScreen = matchMedia("(max-width: 760px)");
  const syncFilters = () => { filters.open = !narrowScreen.matches || filters.hasAttribute("data-invalid"); };
  syncFilters();
  narrowScreen.addEventListener("change", syncFilters);
}

for (const form of document.querySelectorAll("form[data-auto-submit]")) {
  for (const field of form.querySelectorAll("select")) {
    field.addEventListener("change", () => {
      if (typeof form.requestSubmit === "function") form.requestSubmit();
      else form.submit();
    });
  }
}

const categoryMenu = document.querySelector(".nav-category-menu");
if (categoryMenu) {
  document.addEventListener("click", (event) => {
    if (categoryMenu.open && !categoryMenu.contains(event.target)) categoryMenu.open = false;
  });
}
