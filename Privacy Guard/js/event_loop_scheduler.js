/**
 * PrivacyGuard — Frontend Event Loop Scheduler
 *
 * Orchestrates Call Stack -> Microtask Queue -> Macrotask Queue execution order
 * so cryptographic receipt / audit commitments flush immediately in microtasks
 * before UI toast timers or navigation macrotasks execute.
 */
(function (global) {
    function scheduleMicrotaskAudit(fn) {
        if (typeof global.queueMicrotask === "function") {
            global.queueMicrotask(fn);
        } else {
            Promise.resolve().then(fn);
        }
    }

    function scheduleMacrotaskToast(fn, delayMs = 0) {
        return global.setTimeout(fn, delayMs);
    }

    /**
     * Concrete Event Loop execution order for PrivacyGuard UI:
     * 1. Synchronous Call Stack: apply immediate DOM redaction mask.
     * 2. Microtask Queue (`Promise.then` + `queueMicrotask`): commit audit receipt & telemetry before paint.
     * 3. Macrotask Queue (`setTimeout`): show/dismiss toast notification on subsequent event loop turn.
     */
    function runPrioritizedProtectionCycle({ applyRedactionSync, commitAuditMicrotask, notifyMacrotask, delayMs = 0 }) {
        const trace = [];
        trace.push("1. Call Stack: synchronous DOM mask applied");
        if (typeof applyRedactionSync === "function") {
            applyRedactionSync();
        }

        scheduleMacrotaskToast(() => {
            trace.push("4. Macrotask (setTimeout): toast notification cycle");
            if (typeof notifyMacrotask === "function") {
                notifyMacrotask(trace);
            }
        }, delayMs);

        Promise.resolve().then(() => {
            trace.push("2. Microtask (Promise.then): state consistency check");
        });

        scheduleMicrotaskAudit(() => {
            trace.push("3. Microtask (queueMicrotask): audit receipt committed before macrotask");
            if (typeof commitAuditMicrotask === "function") {
                commitAuditMicrotask(trace);
            }
        });

        return trace;
    }

    function verifyEventLoopOrdering() {
        return new Promise((resolve) => {
            const order = [];
            order.push("1. Synchronous (Call Stack)");

            scheduleMacrotaskToast(() => {
                order.push("4. Macrotask (setTimeout 0ms)");
                resolve(order);
            }, 0);

            Promise.resolve().then(() => {
                order.push("2. Microtask (Promise.then)");
            });

            scheduleMicrotaskAudit(() => {
                order.push("3. Microtask (queueMicrotask)");
            });
        });
    }

    global.PrivacyGuardEventLoop = {
        scheduleMicrotaskAudit,
        scheduleMacrotaskToast,
        runPrioritizedProtectionCycle,
        verifyEventLoopOrdering
    };
})(typeof window !== "undefined" ? window : globalThis);
