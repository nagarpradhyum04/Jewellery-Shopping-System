/**
 * Shared Gemini Live Metal Rates & Weight-to-Price Auto-Calculation Helpers
 */

window.GeminiPricing = {
    async refreshLiveRates(buttonEl, onSuccess) {
        const btn = buttonEl;
        const originalText = btn ? btn.textContent : '';
        if (btn) {
            btn.disabled = true;
            btn.textContent = '⟳ Fetching Live Rates...';
        }
        try {
            const resp = await fetch('/api/metal-rates/refresh', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.error || 'Failed to refresh metal rates.');
            }
            if (typeof onSuccess === 'function') {
                onSuccess(data);
            }
            return data;
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = originalText;
            }
        }
    },

    async calculateFromWeight({
        metal_type,
        purity,
        gross_weight,
        stone_weight = 0,
        making_charges = null,
        mode = 'selling',
        item_name = '',
    }) {
        const resp = await fetch('/api/gemini/calculate-price', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                metal_type,
                purity,
                gross_weight,
                stone_weight,
                making_charges,
                mode,
                item_name,
            }),
        });
        const data = await resp.json();
        if (!resp.ok) {
            throw new Error(data.error || 'Price calculation failed.');
        }
        return data;
    },

    formatINR(amount) {
        return '₹ ' + Number(amount || 0).toLocaleString('en-IN', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    },
};
