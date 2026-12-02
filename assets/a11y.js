// Ergänzt fehlende Beschriftungen für Screenreader an Dash-Komponenten,
// die selbst kein aria-label durchreichen (Slider, Checklist, Tabellen-Blätter).
(function () {
    "use strict";

    var buttonLabels = {
        "first-page": "Erste Seite",
        "previous-page": "Vorherige Seite",
        "next-page": "Nächste Seite",
        "last-page": "Letzte Seite"
    };

    function labelAll(root) {
        Object.keys(buttonLabels).forEach(function (name) {
            root.querySelectorAll("button." + name + ":not([aria-label])").forEach(function (button) {
                button.setAttribute("aria-label", buttonLabels[name]);
            });
        });
        root.querySelectorAll("#price-overlays[role='listbox']:not([aria-label])").forEach(function (list) {
            list.setAttribute("aria-label", "Chart-Overlays");
        });
        root.querySelectorAll(".current-page:not([aria-label])").forEach(function (input) {
            input.setAttribute("aria-label", "Seite");
        });
        root.querySelectorAll("#split-years [role='slider']:not([aria-label])").forEach(function (thumb) {
            thumb.setAttribute("aria-label", "Jahre bis zum Ziel");
        });
        root.querySelectorAll("#split-years input[type='number']:not([aria-label])").forEach(function (input) {
            input.setAttribute("aria-label", "Jahre bis zum Ziel");
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        labelAll(document);
    });
    new MutationObserver(function () {
        labelAll(document);
    }).observe(document.documentElement, {childList: true, subtree: true});
})();
