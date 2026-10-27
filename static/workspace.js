/* Focus is presentation only: links and workflow forms retain their own actions. */
document.querySelectorAll("[data-focus-group]").forEach((group) => {
  const cards = [...group.querySelectorAll("[data-focus-card]")];
  const clear = () => cards.forEach((card) => {
    card.classList.remove("is-focus", "is-muted");
    card.querySelector("[data-card-focus]")?.setAttribute("aria-pressed", "false");
  });
  cards.forEach((card) => {
    const toggle = () => {
      const wasFocused = card.classList.contains("is-focus");
      clear();
      if (!wasFocused) cards.forEach((item) => {
        item.classList.toggle("is-focus", item === card);
        item.classList.toggle("is-muted", item !== card);
        item.querySelector("[data-card-focus]")?.setAttribute("aria-pressed", String(item === card));
      });
    };
    const button = document.createElement("button");
    button.type = "button";
    button.className = "card-focus-control";
    button.dataset.cardFocus = "";
    button.textContent = "Focus card";
    const title = card.querySelector("h2, h3")?.textContent.trim() || "review";
    button.setAttribute("aria-label", `Focus card: ${title}`);
    button.setAttribute("aria-pressed", "false");
    card.append(button);
    button.addEventListener("click", toggle);
    card.addEventListener("click", (event) => {
      if (!event.target.closest("a,button,input,select,textarea,label,summary,details")) toggle();
    });
  });
  group.addEventListener("keydown", (event) => { if (event.key === "Escape") clear(); });
  group.addEventListener("focusin", (event) => {
    if (event.target.closest("[data-focus-card]")?.classList.contains("is-muted")) clear();
  });
});

const motionButton = document.querySelector("[data-motion-toggle]");
if (motionButton) {
  const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
  const setPaused = (paused) => {
    document.querySelector(".review-experience").classList.toggle("motion-paused", paused);
    document.querySelectorAll(".dns-flow svg").forEach((svg) => {
      if (paused) svg.pauseAnimations();
      else svg.unpauseAnimations();
    });
    motionButton.setAttribute("aria-pressed", String(paused));
    motionButton.textContent = paused ? "Resume motion" : "Pause motion";
  };
  motionButton.hidden = false;
  setPaused(preference.matches);
  preference.addEventListener("change", (event) => setPaused(event.matches));
  motionButton.addEventListener("click", () => setPaused(motionButton.getAttribute("aria-pressed") !== "true"));
}

// Keep the current stage in view when the mobile rail scrolls horizontally.
const progress = document.querySelector(".remediation-workspace .bind-progress");
const currentStep = progress?.querySelector('[aria-current="step"]');
if (currentStep && progress.scrollWidth > progress.clientWidth) {
  progress.scrollLeft = currentStep.offsetLeft - progress.offsetLeft - (progress.clientWidth - currentStep.offsetWidth) / 2;
}
