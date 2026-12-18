
// ==========================================
// MIDNIGHT ROSE - EVENT GOALS
// VERSION 1.1.0 – GLOBAL EVENT TEST MODE
// ==========================================

(() => {
    "use strict";

    const CONFIG = {

        // Event-Ziele
        followerTarget: 225,
        subscriberTarget: 10,

        // Animationen
        particles: 12,
        celebrationDuration: 6000,

        // Datenaktualisierung
        refreshInterval: 750,
        dataFile: "goals.json",

        debug: false
    };

    const state = {
        followers: null,
        subscribers: null
    };

    const timers = new Map();

    function debug(...args) {
        if (CONFIG.debug) {
            console.log("[MIDNIGHT ROSE]", ...args);
        }
    }

    function celebrate(panel) {

        if (timers.has(panel)) {
            clearTimeout(timers.get(panel));
        }

        panel.classList.add("celebrate");

        const timer = setTimeout(() => {
            panel.classList.remove("celebrate");
            timers.delete(panel);
        }, CONFIG.celebrationDuration);

        timers.set(panel, timer);
    }

    function updateGoal(type, current, target, previous) {

        const panel = document.getElementById(
            `${type}-goal`
        );

        const counter = document.getElementById(
            `${type}-counter`
        );

        const progress = document.getElementById(
            `${type}-progress`
        );

        const percent = document.getElementById(
            `${type}-percent`
        );

        const percentage = current / target * 100;

        counter.textContent = `${current} / ${target}`;

        progress.style.width =
            `${Math.min(100, percentage)}%`;

        percent.textContent =
            `${percentage.toFixed(1)} %`;

        panel.classList.toggle(
            "completed",
            current >= target
        );

        if (
            previous !== null &&
            previous < target &&
            current >= target
        ) {
            celebrate(panel);
        }
    }

    function validCount(value) {
        return (
            Number.isSafeInteger(value) &&
            value >= 0
        );
    }

    function updateGoals(followers, subscribers) {

        if (
            !validCount(followers) ||
            !validCount(subscribers)
        ) {
            throw new Error("Ungültige Zählerstände.");
        }

        updateGoal(
            "follower",
            followers,
            CONFIG.followerTarget,
            state.followers
        );

        updateGoal(
            "sub",
            subscribers,
            CONFIG.subscriberTarget,
            state.subscribers
        );

        state.followers = followers;
        state.subscribers = subscribers;

        debug("Goals aktualisiert:", state);
    }

    function createParticles() {

        const container =
            document.getElementById("particles");

        container.replaceChildren();

        for (let i = 0; i < CONFIG.particles; i++) {

            const particle =
                document.createElement("div");

            particle.className = "particle";

            particle.style.left =
                `${Math.random() * 100}%`;

            particle.style.animationDuration =
                `${8 + Math.random() * 12}s`;

            particle.style.animationDelay =
                `-${Math.random() * 20}s`;

            container.appendChild(particle);
        }
    }

    let lastPreview = false;

    async function previewData() {
        try {
            const response = await fetch("midnight_rose_event_state.json", {
                cache: "no-store", signal: AbortSignal.timeout(1500)
            });
            if (!response.ok) return null;
            const data = await response.json();
            const age = Date.now() / 1000 - data.generated_at;
            if (data.preview?.enabled === true && age >= -1 && age < 4 &&
                validCount(data.preview.stats?.followers) && validCount(data.preview.stats?.subscribers)) {
                return data.preview.stats;
            }
        } catch (error) { debug("Teststatus:", error); }
        return null;
    }

    async function refreshData() {
        const status = document.getElementById("connection-status");
        const badge = document.getElementById("test-badge");
        const test = await previewData();
        const isPreview = test !== null;
        if (isPreview !== lastPreview) {
            state.followers = state.subscribers = null;
            for (const [panel, timer] of timers) {
                clearTimeout(timer);
                panel.classList.remove("celebrate");
            }
            timers.clear();
            lastPreview = isPreview;
        }
        if (badge) badge.style.display = isPreview ? "block" : "none";
        try {
            let data = test;
            if (!data) {
                const response = await fetch(CONFIG.dataFile, {
                    cache: "no-store", signal: AbortSignal.timeout(1500)
                });
                if (!response.ok) throw Error("Goals nicht erreichbar");
                data = await response.json();
            }
            updateGoals(data.followers, data.subscribers);
            if (status) status.textContent = "";
        } catch (error) {
            if (status) status.textContent = "DATEN NICHT AKTUELL";
            if (!isPreview && state.followers === null) {
                for (const type of ["follower", "sub"]) {
                    document.getElementById(type + "-counter").textContent = "—";
                    document.getElementById(type + "-progress").style.width = "0%";
                    document.getElementById(type + "-percent").textContent = "—";
                    document.getElementById(type + "-goal").classList.remove("completed");
                }
            }
            debug("Datenfehler:", error);
        } finally {
            setTimeout(refreshData, CONFIG.refreshInterval);
        }
    }

    createParticles();
    refreshData();
})();
