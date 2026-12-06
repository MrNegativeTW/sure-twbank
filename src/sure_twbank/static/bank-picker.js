// Keep the native select as the form value and the fallback when scripts are disabled.
const select = document.getElementById("bank");
const picker = select.closest(".bank-picker");
const trigger = picker.querySelector(".bank-trigger");
const menu = picker.querySelector('[role="listbox"]');
const caption = trigger.querySelector("span");
const hint = document.getElementById("bank-error");
const options = Array.from(select.options).filter(option => option.value);
let active = -1;

const items = options.map((option, index) => {
  const item = document.createElement("li");
  item.id = `bank-option-${option.value}`;
  item.setAttribute("role", "option");
  item.textContent = option.textContent;
  item.addEventListener("click", () => commit(index));
  menu.append(item);
  return item;
});

function sync() {
  caption.textContent = select.selectedOptions[0].textContent;
  items.forEach((item, i) => {
    item.setAttribute("aria-selected", String(options[i].value === select.value));
  });
  if (select.validity.valid) {
    hint.hidden = true;
    trigger.removeAttribute("aria-invalid");
    trigger.removeAttribute("aria-describedby");
  }
}

function highlight(index) {
  if (active >= 0) items[active].classList.remove("active");
  active = index;
  items[active].classList.add("active");
  trigger.setAttribute("aria-activedescendant", items[active].id);
  // Scroll only the list, so opening the menu does not move the page.
  const top = items[active].offsetTop;
  if (top < menu.scrollTop) menu.scrollTop = top;
  else if (top + items[active].offsetHeight > menu.scrollTop + menu.clientHeight) {
    menu.scrollTop = top + items[active].offsetHeight - menu.clientHeight;
  }
}

function positionMenu() {
  const rect = trigger.getBoundingClientRect();
  const below = window.innerHeight - rect.bottom - 12;
  const above = rect.top - 12;
  const upward = below < menu.scrollHeight && above > below;
  menu.classList.toggle("upward", upward);
  menu.style.maxHeight = Math.max(48, upward ? above : below) + "px";
}

function openMenu(index) {
  const selected = options.findIndex(option => option.value === select.value);
  menu.hidden = false;
  trigger.setAttribute("aria-expanded", "true");
  positionMenu();
  highlight(index ?? Math.max(0, selected));
}

function closeMenu() {
  menu.hidden = true;
  trigger.setAttribute("aria-expanded", "false");
  trigger.removeAttribute("aria-activedescendant");
}

function commit(index) {
  select.value = options[index].value;
  select.dispatchEvent(new Event("input", {bubbles: true}));
  select.dispatchEvent(new Event("change", {bubbles: true}));
  closeMenu();
  trigger.focus();
}

trigger.addEventListener("click", () => menu.hidden ? openMenu() : closeMenu());
trigger.addEventListener("keydown", event => {
  const key = event.key;
  if (key === "Tab") {
    closeMenu();
    return;
  }
  if (key === "Escape" && !menu.hidden) {
    event.preventDefault();
    closeMenu();
    return;
  }
  if (["Enter", " ", "ArrowDown", "ArrowUp", "Home", "End"].includes(key)) {
    event.preventDefault();
    if (key === "Enter" || key === " ") {
      if (menu.hidden) openMenu();
      else commit(active);
    } else if (key === "Home" || key === "End") {
      openMenu(key === "Home" ? 0 : items.length - 1);
    } else if (menu.hidden) {
      openMenu();
    } else {
      highlight(Math.max(0, Math.min(items.length - 1, active + (key === "ArrowDown" ? 1 : -1))));
    }
  } else if (key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
    const index = options.findIndex(option => option.textContent.startsWith(key));
    if (index !== -1) openMenu(index);
  }
});

menu.addEventListener("mousedown", event => event.preventDefault());
trigger.addEventListener("blur", closeMenu);
document.addEventListener("pointerdown", event => {
  if (!menu.hidden && !picker.contains(event.target)) closeMenu();
});
window.addEventListener("resize", () => { if (!menu.hidden) positionMenu(); });
select.addEventListener("change", sync);
window.addEventListener("pageshow", sync);
select.addEventListener("invalid", event => {
  event.preventDefault();
  hint.hidden = false;
  trigger.setAttribute("aria-invalid", "true");
  trigger.setAttribute("aria-describedby", hint.id);
  trigger.focus();
});

sync();
select.labels[0].htmlFor = trigger.id;
select.hidden = true;
trigger.hidden = false;
