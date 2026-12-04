/**
 * PrivacyGuard — Client-Side SPA Router (HTML5 History API + Hash Fallback)
 * Enables zero-reload navigation across /app/scan, /app/purpose, /app/protect,
 * /app/analytics, and /app/loggers using window.history.pushState and popstate.
 */
(function (global) {
    const ROUTES = ["/scan", "/purpose", "/protect", "/analytics", "/loggers"];
    const BASE_PREFIX = "/app";

    function normalizeRoute(pathname, hash) {
        if (hash && hash.startsWith("#/")) {
            const candidate = hash.slice(1);
            return ROUTES.includes(candidate) ? candidate : "/not-found";
        }
        if (pathname && pathname.startsWith(BASE_PREFIX)) {
            const sub = pathname.slice(BASE_PREFIX.length) || "/scan";
            return ROUTES.includes(sub) ? sub : "/not-found";
        }
        return "/scan";
    }

    function navigateTo(routePath, onRouteChange) {
        const clean = routePath.startsWith("#") ? routePath.slice(1) : routePath;
        const normalized = clean.startsWith("/") ? clean : `/${clean}`;
        const targetUrl = `${BASE_PREFIX}${normalized}`;

        if (global.history && typeof global.history.pushState === "function") {
            global.history.pushState({ route: normalized }, "", targetUrl);
        } else {
            global.location.hash = `#${normalized}`;
        }

        if (typeof onRouteChange === "function") {
            onRouteChange(normalized);
        }
    }

    function subscribeToNavigation(onRouteChange) {
        const handlePopState = () => {
            onRouteChange(normalizeRoute(global.location.pathname, global.location.hash));
        };
        const handleHashChange = () => {
            onRouteChange(normalizeRoute(global.location.pathname, global.location.hash));
        };
        global.addEventListener("popstate", handlePopState);
        global.addEventListener("hashchange", handleHashChange);

        return () => {
            global.removeEventListener("popstate", handlePopState);
            global.removeEventListener("hashchange", handleHashChange);
        };
    }

    global.PrivacyGuardRouter = {
        ROUTES,
        BASE_PREFIX,
        normalizeRoute,
        navigateTo,
        subscribeToNavigation
    };
})(typeof window !== "undefined" ? window : globalThis);
