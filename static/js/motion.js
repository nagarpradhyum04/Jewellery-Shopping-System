// LUXE JEWELS - 3D Card Tilt, Staggered Motion & Ambient Sparkle Engine

(function () {
    // 1. Staggered reveal on load and scroll
    function initReveals() {
        const items = document.querySelectorAll('.reveal');
        if (!items.length) return;

        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    const delay = entry.target.dataset.delay || 0;
                    setTimeout(() => {
                        entry.target.classList.add('is-visible');
                    }, Number(delay));
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08 });

        items.forEach((el, idx) => {
            if (!el.dataset.delay) {
                el.dataset.delay = Math.min(idx * 55, 400);
            }
            observer.observe(el);
        });
    }

    // 2. 3D Perspective Tilt & Specular Glow on .tilt-card
    function initTiltCards() {
        const cards = document.querySelectorAll('.tilt-card');
        cards.forEach((card) => {
            card.addEventListener('mousemove', (e) => {
                const rect = card.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                const rx = ((y / rect.height) - 0.5) * -9;
                const ry = ((x / rect.width) - 0.5) * 9;

                card.style.setProperty('--mx', `${(x / rect.width) * 100}%`);
                card.style.setProperty('--my', `${(y / rect.height) * 100}%`);
                card.style.transform = `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-3px)`;
            });

            card.addEventListener('mouseleave', () => {
                card.style.transform = 'perspective(900px) rotateX(0deg) rotateY(0deg) translateY(0)';
            });
        });
    }

    // 3. Animated numeric counter for KPIs
    window.animateCounter = function (el, targetValue, prefix = '', suffix = '', duration = 850) {
        if (!el) return;
        const start = 0;
        const startTime = performance.now();
        const isFloat = !Number.isInteger(targetValue);

        function tick(now) {
            const elapsed = now - startTime;
            const progress = Math.min(elapsed / duration, 1);
            // easeOutExpo
            const eased = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
            const current = start + (targetValue - start) * eased;

            const formatted = isFloat
                ? Math.round(current).toLocaleString('en-IN')
                : Math.round(current).toLocaleString('en-IN');

            el.textContent = `${prefix}${formatted}${suffix}`;
            if (progress < 1) requestAnimationFrame(tick);
        }

        requestAnimationFrame(tick);
    };

    // 4. Ambient Gold Dust Particles
    function initParticles() {
        const canvas = document.getElementById('luxe-particles');
        if (!canvas) return;
        const ctx = canvas.getContext('2d');
        let w = (canvas.width = window.innerWidth);
        let h = (canvas.height = window.innerHeight);

        const particles = Array.from({ length: 34 }, () => ({
            x: Math.random() * w,
            y: Math.random() * h,
            r: Math.random() * 1.8 + 0.5,
            vx: (Math.random() - 0.5) * 0.25,
            vy: -Math.random() * 0.35 - 0.1,
            alpha: Math.random() * 0.55 + 0.15,
            pulse: Math.random() * Math.PI * 2
        }));

        window.addEventListener('resize', () => {
            w = canvas.width = window.innerWidth;
            h = canvas.height = window.innerHeight;
        });

        function loop() {
            ctx.clearRect(0, 0, w, h);
            for (const p of particles) {
                p.x += p.vx;
                p.y += p.vy;
                p.pulse += 0.025;
                if (p.y < -10) { p.y = h + 10; p.x = Math.random() * w; }
                if (p.x < -10) p.x = w + 10;
                if (p.x > w + 10) p.x = -10;

                const a = p.alpha * (0.65 + 0.35 * Math.sin(p.pulse));
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
                ctx.fillStyle = `rgba(243, 215, 120, ${a.toFixed(3)})`;
                ctx.fill();
            }
            requestAnimationFrame(loop);
        }
        loop();
    }

    // 5. Mobile sidebar toggle
    window.toggleSidebar = function () {
        const sb = document.querySelector('.sidebar');
        if (sb) sb.classList.toggle('open');
    };

    document.addEventListener('DOMContentLoaded', () => {
        initReveals();
        initTiltCards();
        initParticles();
    });
})();
