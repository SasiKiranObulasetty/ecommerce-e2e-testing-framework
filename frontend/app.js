const state = {
  token: localStorage.getItem("novacart_token") || null,
  user: null,
  category: "All",
  products: [],
  categories: [],
  cart: null,
};

const els = {
  searchForm: document.getElementById("searchForm"),
  searchInput: document.getElementById("searchInput"),
  categoryPills: document.getElementById("categoryPills"),
  minPriceInput: document.getElementById("minPriceInput"),
  maxPriceInput: document.getElementById("maxPriceInput"),
  inStockOnly: document.getElementById("inStockOnly"),
  sortSelect: document.getElementById("sortSelect"),
  resetFiltersBtn: document.getElementById("resetFiltersBtn"),
  resultsCount: document.getElementById("resultsCount"),
  healthStatus: document.getElementById("healthStatus"),
  productGrid: document.getElementById("productGrid"),
  cartBadge: document.getElementById("cartBadge"),
  cartAuthNotice: document.getElementById("cartAuthNotice"),
  cartItems: document.getElementById("cartItems"),
  clearCartBtn: document.getElementById("clearCartBtn"),
  couponForm: document.getElementById("couponForm"),
  couponInput: document.getElementById("couponInput"),
  removeCouponBtn: document.getElementById("removeCouponBtn"),
  activeCouponBadge: document.getElementById("activeCouponBadge"),
  subtotalVal: document.getElementById("subtotalVal"),
  discountVal: document.getElementById("discountVal"),
  shippingVal: document.getElementById("shippingVal"),
  taxVal: document.getElementById("taxVal"),
  totalVal: document.getElementById("totalVal"),
  checkoutForm: document.getElementById("checkoutForm"),
  shipName: document.getElementById("shipName"),
  shipAddress: document.getElementById("shipAddress"),
  payLast4: document.getElementById("payLast4"),
  checkoutBtn: document.getElementById("checkoutBtn"),
  authOpenBtn: document.getElementById("authOpenBtn"),
  userChip: document.getElementById("userChip"),
  userNameDisplay: document.getElementById("userNameDisplay"),
  logoutBtn: document.getElementById("logoutBtn"),
  authModal: document.getElementById("authModal"),
  authCloseBtn: document.getElementById("authCloseBtn"),
  tabLogin: document.getElementById("tabLogin"),
  tabRegister: document.getElementById("tabRegister"),
  loginForm: document.getElementById("loginForm"),
  registerForm: document.getElementById("registerForm"),
  ordersBtn: document.getElementById("ordersBtn"),
  ordersModal: document.getElementById("ordersModal"),
  ordersCloseBtn: document.getElementById("ordersCloseBtn"),
  ordersList: document.getElementById("ordersList"),
  toast: document.getElementById("toast"),
};

function showToast(message, isError = false) {
  els.toast.textContent = message;
  els.toast.classList.toggle("error", isError);
  els.toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => els.toast.classList.add("hidden"), 3200);
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `Request failed (${resp.status})`);
  }
  return data;
}

function money(val) {
  return `$${Number(val || 0).toFixed(2)}`;
}

async function loadHealth() {
  try {
    const data = await apiFetch("/health");
    els.healthStatus.textContent = `API: ${data.status} (${data.products_seeded} items)`;
  } catch {
    els.healthStatus.textContent = "API: offline";
  }
}

async function syncUserSession() {
  if (!state.token) {
    state.user = null;
    state.cart = null;
    renderAuthHeader();
    renderCart();
    return;
  }
  try {
    state.user = await apiFetch("/api/auth/me");
    renderAuthHeader();
    await loadCart();
  } catch {
    state.token = null;
    state.user = null;
    localStorage.removeItem("novacart_token");
    renderAuthHeader();
    renderCart();
  }
}

function renderAuthHeader() {
  const loggedIn = Boolean(state.user);
  els.authOpenBtn.classList.toggle("hidden", loggedIn);
  els.userChip.classList.toggle("hidden", !loggedIn);
  els.cartAuthNotice.classList.toggle("hidden", loggedIn);
  els.checkoutBtn.disabled = !loggedIn;
  if (loggedIn) {
    els.userNameDisplay.textContent = state.user.full_name;
  }
}

async function loadCatalog() {
  const params = new URLSearchParams();
  if (els.searchInput.value.trim()) params.set("q", els.searchInput.value.trim());
  if (state.category && state.category !== "All") params.set("category", state.category);
  if (els.minPriceInput.value) params.set("min_price", els.minPriceInput.value);
  if (els.maxPriceInput.value) params.set("max_price", els.maxPriceInput.value);
  if (els.inStockOnly.checked) params.set("in_stock_only", "true");
  params.set("sort", els.sortSelect.value);

  try {
    const data = await apiFetch(`/api/products?${params.toString()}`);
    state.products = data.items;
    state.categories = ["All", ...data.categories];
    renderCategories();
    renderProducts();
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderCategories() {
  els.categoryPills.innerHTML = "";
  for (const cat of state.categories) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `pill ${state.category === cat ? "active" : ""}`;
    btn.textContent = cat;
    btn.addEventListener("click", () => {
      state.category = cat;
      loadCatalog();
    });
    els.categoryPills.appendChild(btn);
  }
}

function renderProducts() {
  els.resultsCount.textContent = `Showing ${state.products.length} product(s)`;
  els.productGrid.innerHTML = "";

  if (!state.products.length) {
    els.productGrid.innerHTML = `<div class="notice">No products match your filters.</div>`;
    return;
  }

  for (const p of state.products) {
    const card = document.createElement("article");
    card.className = "product-card";
    const inStock = p.stock > 0;
    card.innerHTML = `
      <div>
        <div class="product-top">
          <span class="product-emoji">${p.image_emoji}</span>
          <span class="stock-badge ${inStock ? "stock-ok" : "stock-out"}">
            ${inStock ? `${p.stock} in stock` : "Out of stock"}
          </span>
        </div>
        <div class="product-cat">${p.category} · ${p.sku}</div>
        <h3 class="product-title">${p.name}</h3>
        <p class="product-desc">${p.description}</p>
      </div>
      <div class="product-footer">
        <span class="price">${money(p.price)}</span>
        <button class="btn btn-primary btn-sm" ${!inStock ? "disabled" : ""} data-add-id="${p.id}">
          ${inStock ? "Add to Cart" : "Unavailable"}
        </button>
      </div>
    `;
    const addBtn = card.querySelector("[data-add-id]");
    addBtn.addEventListener("click", () => handleAddToCart(p.id));
    els.productGrid.appendChild(card);
  }
}

async function loadCart() {
  if (!state.token) return;
  try {
    state.cart = await apiFetch("/api/cart");
    renderCart();
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderCart() {
  const cart = state.cart;
  if (!cart) {
    els.cartBadge.textContent = "0";
    els.cartItems.innerHTML = "";
    els.subtotalVal.textContent = "$0.00";
    els.discountVal.textContent = "-$0.00";
    els.shippingVal.textContent = "$0.00";
    els.taxVal.textContent = "$0.00";
    els.totalVal.textContent = "$0.00";
    els.removeCouponBtn.classList.add("hidden");
    els.activeCouponBadge.classList.add("hidden");
    return;
  }

  els.cartBadge.textContent = String(cart.item_count);
  els.subtotalVal.textContent = money(cart.subtotal);
  els.discountVal.textContent = `-${money(cart.discount_amount)}`;
  els.shippingVal.textContent = money(cart.shipping_amount);
  els.taxVal.textContent = money(cart.tax_amount);
  els.totalVal.textContent = money(cart.total_amount);

  if (cart.coupon_code) {
    els.activeCouponBadge.textContent = `Applied coupon: ${cart.coupon_code} (-${money(cart.discount_amount)})`;
    els.activeCouponBadge.classList.remove("hidden");
    els.removeCouponBtn.classList.remove("hidden");
  } else {
    els.activeCouponBadge.classList.add("hidden");
    els.removeCouponBtn.classList.add("hidden");
  }

  els.cartItems.innerHTML = "";
  if (!cart.items.length) {
    els.cartItems.innerHTML = `<div class="order-meta">Your cart is empty.</div>`;
    return;
  }

  for (const item of cart.items) {
    const row = document.createElement("div");
    row.className = "cart-item";
    row.innerHTML = `
      <div class="cart-item-info">
        <div class="cart-item-title">${item.image_emoji} ${item.name}</div>
        <div class="order-meta">${money(item.unit_price)} × ${item.quantity} = ${money(item.line_total)}</div>
      </div>
      <div class="qty-controls">
        <button class="btn btn-ghost btn-sm" data-dec="${item.product_id}">-</button>
        <span>${item.quantity}</span>
        <button class="btn btn-ghost btn-sm" data-inc="${item.product_id}">+</button>
        <button class="btn btn-ghost btn-sm" data-del="${item.product_id}">✕</button>
      </div>
    `;
    row.querySelector(`[data-dec="${item.product_id}"]`).addEventListener("click", () =>
      handleUpdateQty(item.product_id, item.quantity - 1)
    );
    row.querySelector(`[data-inc="${item.product_id}"]`).addEventListener("click", () =>
      handleUpdateQty(item.product_id, item.quantity + 1)
    );
    row.querySelector(`[data-del="${item.product_id}"]`).addEventListener("click", () =>
      handleRemoveItem(item.product_id)
    );
    els.cartItems.appendChild(row);
  }
}

async function handleAddToCart(productId) {
  if (!state.token) {
    openAuthModal("login");
    showToast("Please sign in to add items to your cart");
    return;
  }
  try {
    state.cart = await apiFetch("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, quantity: 1 }),
    });
    renderCart();
    showToast("Added to cart");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function handleUpdateQty(productId, qty) {
  try {
    state.cart = await apiFetch(`/api/cart/items/${productId}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity: qty }),
    });
    renderCart();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function handleRemoveItem(productId) {
  try {
    state.cart = await apiFetch(`/api/cart/items/${productId}`, { method: "DELETE" });
    renderCart();
  } catch (err) {
    showToast(err.message, true);
  }
}

function openAuthModal(tab = "login") {
  els.authModal.classList.remove("hidden");
  const isLogin = tab === "login";
  els.tabLogin.classList.toggle("active", isLogin);
  els.tabRegister.classList.toggle("active", !isLogin);
  els.loginForm.classList.toggle("hidden", !isLogin);
  els.registerForm.classList.toggle("hidden", isLogin);
}

els.authOpenBtn.addEventListener("click", () => openAuthModal("login"));
els.authCloseBtn.addEventListener("click", () => els.authModal.classList.add("hidden"));
els.tabLogin.addEventListener("click", () => openAuthModal("login"));
els.tabRegister.addEventListener("click", () => openAuthModal("register"));

els.loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("loginEmail").value,
        password: document.getElementById("loginPassword").value,
      }),
    });
    state.token = res.access_token;
    state.user = res.user;
    localStorage.setItem("novacart_token", res.access_token);
    els.authModal.classList.add("hidden");
    renderAuthHeader();
    await loadCart();
    showToast(`Welcome back, ${res.user.full_name}`);
  } catch (err) {
    showToast(err.message, true);
  }
});

els.registerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: document.getElementById("regName").value,
        email: document.getElementById("regEmail").value,
        password: document.getElementById("regPassword").value,
      }),
    });
    state.token = res.access_token;
    state.user = res.user;
    localStorage.setItem("novacart_token", res.access_token);
    els.authModal.classList.add("hidden");
    renderAuthHeader();
    await loadCart();
    showToast(`Account created for ${res.user.full_name}`);
  } catch (err) {
    showToast(err.message, true);
  }
});

els.logoutBtn.addEventListener("click", () => {
  state.token = null;
  state.user = null;
  state.cart = null;
  localStorage.removeItem("novacart_token");
  renderAuthHeader();
  renderCart();
  showToast("Signed out");
});

els.searchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  loadCatalog();
});
els.sortSelect.addEventListener("change", loadCatalog);
els.inStockOnly.addEventListener("change", loadCatalog);
els.minPriceInput.addEventListener("change", loadCatalog);
els.maxPriceInput.addEventListener("change", loadCatalog);
els.resetFiltersBtn.addEventListener("click", () => {
  els.searchInput.value = "";
  els.minPriceInput.value = "";
  els.maxPriceInput.value = "";
  els.inStockOnly.checked = false;
  els.sortSelect.value = "id_asc";
  state.category = "All";
  loadCatalog();
});

els.clearCartBtn.addEventListener("click", async () => {
  if (!state.token) return;
  try {
    state.cart = await apiFetch("/api/cart", { method: "DELETE" });
    renderCart();
    showToast("Cart cleared");
  } catch (err) {
    showToast(err.message, true);
  }
});

els.couponForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.token) {
    openAuthModal("login");
    return;
  }
  const code = els.couponInput.value.trim();
  if (!code) return;
  try {
    state.cart = await apiFetch("/api/cart/coupon", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    renderCart();
    showToast(`Coupon ${code.toUpperCase()} applied`);
  } catch (err) {
    showToast(err.message, true);
  }
});

els.removeCouponBtn.addEventListener("click", async () => {
  if (!state.token) return;
  try {
    state.cart = await apiFetch("/api/cart/coupon", { method: "DELETE" });
    els.couponInput.value = "";
    renderCart();
    showToast("Coupon removed");
  } catch (err) {
    showToast(err.message, true);
  }
});

els.checkoutForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.token) {
    openAuthModal("login");
    return;
  }
  try {
    const order = await apiFetch("/api/checkout", {
      method: "POST",
      body: JSON.stringify({
        shipping_name: els.shipName.value,
        shipping_address: els.shipAddress.value,
        payment_last4: els.payLast4.value,
      }),
    });
    els.checkoutForm.reset();
    els.couponInput.value = "";
    await Promise.all([loadCart(), loadCatalog()]);
    showToast(`Order ${order.order_number} confirmed! Total: ${money(order.total_amount)}`);
  } catch (err) {
    showToast(err.message, true);
  }
});

els.ordersBtn.addEventListener("click", async () => {
  if (!state.token) {
    openAuthModal("login");
    showToast("Sign in to view your order history");
    return;
  }
  els.ordersModal.classList.remove("hidden");
  els.ordersList.innerHTML = "Loading orders...";
  try {
    const data = await apiFetch("/api/orders");
    if (!data.orders.length) {
      els.ordersList.innerHTML = `<div class="order-meta">No orders placed yet.</div>`;
      return;
    }
    els.ordersList.innerHTML = data.orders
      .map(
        (ord) => `
        <div class="order-card">
          <div class="order-head">
            <span>${ord.order_number}</span>
            <span>${money(ord.total_amount)}</span>
          </div>
          <div class="order-meta">
            Status: ${ord.status} · Card ****${ord.payment_last4}
            ${ord.coupon_code ? ` · Coupon: ${ord.coupon_code} (-${money(ord.discount_amount)})` : ""}
          </div>
          <div class="order-meta">
            ${ord.items.map((i) => `${i.product_name} × ${i.quantity} (${money(i.line_total)})`).join("<br/>")}
          </div>
        </div>
      `
      )
      .join("");
  } catch (err) {
    els.ordersList.innerHTML = `<div class="notice">${err.message}</div>`;
  }
});

els.ordersCloseBtn.addEventListener("click", () => els.ordersModal.classList.add("hidden"));

loadHealth();
loadCatalog();
syncUserSession();
