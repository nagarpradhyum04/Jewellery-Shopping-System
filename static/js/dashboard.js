let dashViewer = null;
let dashSpin = true;
let dashWire = false;
let dashGlass = true;
let dashPhotoMode = false;
let currentDashItem = null;

async function loadDashboard() {
    try {
        const response = await fetch('/api/dashboard-stats');
        const data = await response.json();

        window.animateCounter(document.getElementById('products'), data.products);
        window.animateCounter(document.getElementById('customers'), data.customers);
        window.animateCounter(document.getElementById('sales'), data.sales, '₹ ');
        window.animateCounter(document.getElementById('stock'), data.low_stock);
    } catch (error) {
        console.error('Dashboard loading error:', error);
    }
}

function initDash3D() {
    const canvas = document.getElementById('dashJewelCanvas');
    if (!canvas || !window.Jewel3DViewer) return;

    dashViewer = new Jewel3DViewer(canvas, { autoRotate: true });
    const items = window.DASH_ITEMS || [];
    if (items.length > 0) {
        switchDashJewel(items[0].item_id);
    }
}

function switchDashJewel(itemId) {
    const items = window.DASH_ITEMS || [];
    const item = items.find((i) => String(i.item_id) === String(itemId));
    if (!item || !dashViewer) return;
    currentDashItem = item;
    dashViewer.loadItem(item, { preferPhoto3D: dashPhotoMode });
    const badge = document.getElementById('dash3dBadge');
    if (badge) {
        badge.textContent = `✨ ${item.purity || ''} ${item.metal_type} • ₹ ${Number(item.selling_price).toLocaleString('en-IN')}`;
    }
}

function toggleDashPhoto3D() {
    if (!dashViewer || !currentDashItem) return;
    dashPhotoMode = !dashPhotoMode;
    dashViewer.loadItem(currentDashItem, { preferPhoto3D: dashPhotoMode });
    const btn = document.getElementById('dashPhotoModeBtn');
    if (btn) btn.classList.toggle('active', dashPhotoMode);
}

function toggleDashSpin() {
    if (!dashViewer) return;
    dashSpin = !dashSpin;
    dashViewer.setAutoRotate(dashSpin);
    document.getElementById('dashSpinBtn').classList.toggle('active', dashSpin);
}

function toggleDashWire() {
    if (!dashViewer) return;
    dashWire = !dashWire;
    dashViewer.setWireframe(dashWire);
    document.getElementById('dashWireBtn').classList.toggle('active', dashWire);
}

function toggleDashGlass() {
    if (!dashViewer) return;
    dashGlass = !dashGlass;
    dashViewer.setGlassEffect(dashGlass);
    const btn = document.getElementById('dashGlassBtn');
    if (btn) btn.classList.toggle('active', dashGlass);
}

function openDashItemFullModal() {
    if (currentDashItem && window.openJewel3DModal) {
        window.openJewel3DModal(currentDashItem);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    loadDashboard();
    initDash3D();
});
