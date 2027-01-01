const main = document.querySelector("main");
const nav = document.querySelector("#nav");
const notice = document.querySelector("#notice");

let username = null;
let nextNotice = "";
let renderCount = 0;

// --- Helpers ---

// Text is always added as text, never as HTML, so item names can't run code.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child) => child != null));
  return node;
}

const link = (text, href) => el("a", { href }, text);

const money = (cents) =>
  (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });

async function api(method, path, body) {
  let response, data;
  try {
    response = await fetch("/api" + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body && JSON.stringify(body),
    });
    data = await response.json();
  } catch {
    throw new Error("Can't reach the shop. Is server.js still running?");
  }
  if (response.status === 401 && path !== "/login") {
    username = null;
    go("#/login", "Please log in again.");
  }
  if (!response.ok) throw new Error(data.error);
  return data;
}

// Open a page, optionally with a message at the top of it.
function go(hash, message = "") {
  nextNotice = message;
  if (location.hash === hash) render();
  else location.hash = hash;
}

function field(text, name, props = {}) {
  return el("label", {}, text, el("input", { name, required: true, ...props }));
}

function makeForm(fields, buttonText, onSubmit, props = {}) {
  const error = el("p", { className: "error", role: "alert" });
  const button = el("button", { type: "submit" }, buttonText);
  const form = el("form", props, ...fields, button, error);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    button.disabled = true;
    try {
      await onSubmit(Object.fromEntries(new FormData(form)));
    } catch (problem) {
      error.textContent = problem.message;
    } finally {
      button.disabled = false;
    }
  });
  return form;
}

function newPasswordFields() {
  const props = { type: "password", autocomplete: "new-password", minLength: 8 };
  return [
    field("New password (at least 8 characters)", "password", props),
    field("Confirm password", "confirm", props),
  ];
}

function checkPasswordsMatch(data) {
  if (data.password !== data.confirm) throw new Error("Passwords do not match.");
}

// --- Account pages ---

function loginPage() {
  return [
    el("h1", {}, "Log in"),
    makeForm(
      [
        field("Username", "username", { autocomplete: "username" }),
        field("Password", "password", { type: "password", autocomplete: "current-password" }),
      ],
      "Log in",
      async (data) => {
        ({ username } = await api("POST", "/login", data));
        go("#/items");
      },
      { className: "panel" }
    ),
    el("div", { className: "links" },
      link("Create an account", "#/register"),
      link("Forgot password?", "#/forgot")),
  ];
}

function registerPage() {
  return [
    el("h1", {}, "Create an account"),
    makeForm(
      [
        field("Username", "username", { autocomplete: "username" }),
        field("Email", "email", { type: "email", autocomplete: "email" }),
        ...newPasswordFields(),
      ],
      "Create account",
      async (data) => {
        checkPasswordsMatch(data);
        ({ username } = await api("POST", "/register", data));
        go("#/items", `Welcome, ${username}. Your account is ready.`);
      },
      { className: "panel" }
    ),
    el("div", { className: "links" }, link("Log in instead", "#/login")),
  ];
}

function forgotPage() {
  return [
    el("h1", {}, "Forgot password"),
    makeForm(
      [field("Username", "username", { autocomplete: "username" })],
      "Send reset code",
      async (data) => {
        await api("POST", "/forgot", data);
        go("#/reset",
          "If that account exists, a reset code was sent. Email isn't set up yet, " +
          "so look for the code in the terminal where the shop is running.");
      },
      { className: "panel" }
    ),
    el("div", { className: "links" }, link("Back to log in", "#/login")),
  ];
}

function resetPage() {
  return [
    el("h1", {}, "Reset password"),
    makeForm(
      [field("Reset code", "code", { autocomplete: "one-time-code" }), ...newPasswordFields()],
      "Change password",
      async (data) => {
        checkPasswordsMatch(data);
        await api("POST", "/reset", data);
        username = null;
        go("#/login", "Password changed. Log in with your new password.");
      },
      { className: "panel" }
    ),
    el("div", { className: "links" }, link("Send a new code", "#/forgot")),
  ];
}

// --- Item pages ---

function itemFields(item) {
  return [
    field("Name", "name", { value: item?.name ?? "" }),
    field("Price in dollars", "price", {
      inputMode: "decimal",
      placeholder: "19.99",
      value: item ? (item.price_cents / 100).toFixed(2) : "",
    }),
    field("Description (optional)", "description", {
      required: false,
      value: item?.description ?? "",
    }),
  ];
}

function addToCartForm(item) {
  const quantity = el("input", {
    name: "quantity", type: "number", min: 1, max: 99, value: 1, required: true,
    ariaLabel: `Quantity of ${item.name}`,
  });
  return makeForm([quantity], "Add to cart", async (data) => {
    const cart = await api("POST", "/cart", {
      item_id: item.id,
      quantity: Number(data.quantity),
    });
    showNav(cart);
    notice.textContent = `Added ${data.quantity} x ${item.name} to your cart.`;
  }, { className: "inline" });
}

async function itemsPage() {
  const list = el("ul", { className: "rows" });
  function show(items, search = "") {
    const empty = search
      ? `No items match "${search}".`
      : "There are no items yet. Add the first one below.";
    list.replaceChildren(
      ...(items.length ? items.map(itemRow) : [el("li", { className: "muted" }, empty)])
    );
  }
  show(await api("GET", "/items"));

  return [
    el("h1", {}, "Items"),
    el("div", { className: "toolbar" },
      makeForm(
        [field("Search items", "search", { type: "search", required: false })],
        "Search",
        async ({ search }) => {
          show(await api("GET", "/items?search=" + encodeURIComponent(search)), search.trim());
        },
        { className: "inline" }
      ),
      makeForm(
        [field("Item ID", "id", { type: "number", min: 1 })],
        "Open",
        async ({ id }) => go(`#/items/${id}`),
        { className: "inline" }
      )),
    list,
    el("h2", {}, "Add an item"),
    makeForm(itemFields(), "Add item", async (data) => {
      const item = await api("POST", "/items", data);
      go("#/items", `${item.name} was added.`);
    }, { className: "panel" }),
  ];
}

function itemRow(item) {
  return el("li", {},
    el("div", { className: "grow" },
      link(item.name, `#/items/${item.id}`),
      el("p", { className: "muted" }, `ID ${item.id}`, item.description && ` · ${item.description}`)),
    el("span", { className: "price" }, money(item.price_cents)),
    addToCartForm(item));
}

async function itemPage(id) {
  const item = await api("GET", `/items/${id}`);

  // Deleting is permanent, so it takes a second click.
  const error = el("p", { className: "error", role: "alert" });
  const remove = el("button", { type: "button", className: "danger" }, "Delete item");
  let confirmed = false;
  remove.addEventListener("click", async () => {
    if (!confirmed) {
      confirmed = true;
      remove.textContent = "Click again to delete for good";
      return;
    }
    try {
      await api("DELETE", `/items/${id}`);
      go("#/items", `${item.name} was deleted.`);
    } catch (problem) {
      error.textContent = problem.message;
    }
  });

  return [
    el("h1", {}, item.name),
    el("p", { className: "muted" }, `ID ${item.id}`, item.description && ` · ${item.description}`),
    el("p", { className: "price" }, money(item.price_cents)),
    addToCartForm(item),
    el("h2", {}, "Edit item"),
    makeForm(itemFields(item), "Save changes", async (data) => {
      const updated = await api("PUT", `/items/${id}`, data);
      go(`#/items/${id}`, `${updated.name} was updated.`);
    }, { className: "panel" }),
    el("h2", {}, "Delete item"),
    el("p", { className: "muted" }, "This also removes it from every cart."),
    remove,
    error,
    el("div", { className: "links" }, link("Back to items", "#/items")),
  ];
}

// --- Cart and orders ---

function lineRow(line) {
  return el("li", {},
    el("span", { className: "grow" }, `${line.quantity} x ${line.name}`),
    el("span", { className: "price" }, money(line.quantity * line.price_cents)));
}

function totalRow(cents) {
  return el("li", { className: "total" },
    el("span", { className: "grow" }, "Total"),
    el("span", { className: "price" }, money(cents)));
}

function paymentChoice(text, value, checked = false) {
  return el("label", { className: "choice" },
    el("input", { type: "radio", name: "payment_method", value, checked }), text);
}

async function cartPage() {
  const cart = await api("GET", "/cart");
  if (!cart.length) {
    return [
      el("h1", {}, "Cart"),
      el("p", {}, "Your cart is empty. ", link("Browse items", "#/items")),
    ];
  }
  const total = cart.reduce((sum, line) => sum + line.quantity * line.price_cents, 0);
  return [
    el("h1", {}, "Cart"),
    el("ul", { className: "rows" }, ...cart.map(lineRow), totalRow(total)),
    el("h2", {}, "Checkout"),
    makeForm(
      [
        field("Delivery address", "address", { autocomplete: "street-address" }),
        el("fieldset", {},
          el("legend", {}, "Payment method"),
          paymentChoice("Cash on delivery", "cod", true),
          paymentChoice("Fake bank link (test only, no real money)", "bank_link")),
      ],
      "Place order",
      async (data) => {
        const order = await api("POST", "/checkout", data);
        go("#/orders", order.payment_link
          ? `Order ${order.id} is waiting for payment. Use its payment link below.`
          : `Order ${order.id} is placed. Pay in cash when it arrives.`);
      },
      { className: "panel" }
    ),
  ];
}

const STATUS_TEXT = {
  placed: "Placed, pay cash on delivery",
  awaiting_payment: "Waiting for payment",
  paid: "Paid",
  payment_declined: "Payment declined, items returned to cart",
};

function orderPanel(order) {
  return el("section", { className: "panel order" },
    el("div", { className: "order-head" },
      el("h2", {}, `Order ${order.id}`),
      el("span", {}, STATUS_TEXT[order.status])),
    el("ul", { className: "rows" }, ...order.items.map(lineRow), totalRow(order.total_cents)),
    el("p", { className: "muted" }, `Deliver to: ${order.address}`),
    order.payment_link && el("a", {
      className: "button", href: order.payment_link, target: "_blank", rel: "noopener",
    }, "Pay at the fake bank"));
}

async function ordersPage() {
  const orders = await api("GET", "/orders");
  return [
    el("h1", {}, "Orders"),
    ...(orders.length
      ? orders.map(orderPanel)
      : [el("p", {}, "You have no orders yet. ", link("Browse items", "#/items"))]),
  ];
}

// --- Navigation ---

const PUBLIC_PAGES = {
  "#/login": loginPage,
  "#/register": registerPage,
  "#/forgot": forgotPage,
  "#/reset": resetPage,
};

const SHOP_PAGES = {
  "#/items": itemsPage,
  "#/cart": cartPage,
  "#/orders": ordersPage,
};

function showNav(cart) {
  if (!username) return nav.replaceChildren();
  const count = cart.reduce((sum, line) => sum + line.quantity, 0);
  const links = [
    link("Items", "#/items"),
    link(`Cart (${count})`, "#/cart"),
    link("Orders", "#/orders"),
  ];
  for (const item of links) {
    if (location.hash.startsWith(item.hash)) item.setAttribute("aria-current", "page");
  }
  const logout = el("button", { type: "button", className: "plain" }, "Log out");
  logout.addEventListener("click", async () => {
    try {
      await api("POST", "/logout", {});
      username = null;
      go("#/login", "You are logged out.");
    } catch (problem) {
      notice.textContent = problem.message;
    }
  });
  nav.replaceChildren(...links, el("span", { className: "muted" }, username), logout);
}

async function render() {
  const current = ++renderCount;
  const hash = location.hash;
  const itemId = hash.match(/^#\/items\/(\d+)$/)?.[1];
  const publicPage = PUBLIC_PAGES[hash];

  if (!username && !publicPage) return location.replace("#/login");
  const page = publicPage ?? (itemId ? () => itemPage(itemId) : SHOP_PAGES[hash]);
  if (!page) return location.replace("#/items");

  let content, cart = [];
  try {
    [content, cart] = await Promise.all([page(), username ? api("GET", "/cart") : []]);
  } catch (problem) {
    content = [
      el("h1", {}, "Something went wrong"),
      el("p", { className: "error", role: "alert" }, problem.message),
      el("p", {}, link("Back to items", "#/items")),
    ];
  }
  if (current !== renderCount) return; // a newer page was opened meanwhile

  showNav(cart);
  notice.textContent = nextNotice;
  nextNotice = "";
  main.className = publicPage ? "narrow" : "";
  main.replaceChildren(...content);
}

window.addEventListener("hashchange", () => {
  window.scrollTo(0, 0);
  render();
});

// Coming back from the bank tab: show the new payment status.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && location.hash === "#/orders") render();
});

(async function start() {
  try {
    ({ username } = await api("GET", "/me"));
  } catch (problem) {
    notice.textContent = problem.message;
    return;
  }
  render();
})();
