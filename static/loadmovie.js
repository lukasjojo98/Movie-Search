const selectedListIds = new Set();

function addMovieToList(row) {
  const listIdCell = row.querySelector("[data-list-id]");
  if (!listIdCell) return;
  const listId = listIdCell.getAttribute("data-list-id");
  const hiddenInput = document.querySelector(`.list-hidden-input[value="${listId}"]`);

  if (selectedListIds.has(listId)) {
    selectedListIds.delete(listId);
    row.classList.remove("is-selected");
    if (hiddenInput) hiddenInput.setAttribute("disabled", "");
  } else {
    selectedListIds.add(listId);
    row.classList.add("is-selected");
    if (hiddenInput) hiddenInput.removeAttribute("disabled");
  }

  const counter = document.getElementById("selectedLists");
  if (counter) {
    const count = selectedListIds.size;
    counter.textContent = count === 1 ? "1 list selected" : `${count} lists selected`;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const reviewModal = document.getElementById("myModal");
  const listModal = document.getElementById("myModal2");
  const reviewBtn = document.getElementById("reviewButton");
  const listBtn = document.getElementById("listButton");

  const closeAllModals = () => {
    if (reviewModal) reviewModal.classList.remove("is-open");
    if (listModal) listModal.classList.remove("is-open");
  };

  if (reviewBtn && reviewModal) {
    reviewBtn.addEventListener("click", () => {
      const posterImg = document.getElementById("image");
      const reviewImg = document.getElementById("reviewImage");
      if (posterImg && reviewImg) reviewImg.src = posterImg.src;
      reviewModal.classList.add("is-open");
      const textarea = document.getElementById("reviewText");
      if (textarea) textarea.focus();
    });
  }

  if (listBtn && listModal) {
    listBtn.addEventListener("click", () => {
      listModal.classList.add("is-open");
    });
  }

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", closeAllModals);
  });

  [reviewModal, listModal].forEach((modal) => {
    if (!modal) return;
    modal.addEventListener("click", (event) => {
      if (event.target === modal) closeAllModals();
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeAllModals();
  });

  const ratingForm = document.getElementById("rating-form");
  if (ratingForm) {
    ratingForm.querySelectorAll('input[name="rating"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        ratingForm.submit();
      });
    });
  }

  const watchBtn = document.getElementById("watchToggleBtn");
  if (watchBtn) {
    watchBtn.addEventListener("click", async () => {
      const movieId = watchBtn.getAttribute("data-movie-id");
      const res = await fetch("/watch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ movie_id: movieId }),
      });
      if (res.ok) {
        const data = await res.json();
        watchBtn.classList.toggle("is-active", Boolean(data.watched));
        const label = watchBtn.querySelector("[data-label]");
        if (label) label.textContent = data.watched ? "Watched" : "Watch";
      }
    });
  }

  const watchlistBtn = document.getElementById("watchlistToggleBtn");
  if (watchlistBtn) {
    watchlistBtn.addEventListener("click", async () => {
      const movieId = watchlistBtn.getAttribute("data-movie-id");
      const res = await fetch("/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ movie_id: movieId }),
      });
      if (res.ok) {
        const data = await res.json();
        watchlistBtn.classList.toggle("is-active", Boolean(data.in_watchlist));
        const label = watchlistBtn.querySelector("[data-label]");
        if (label) label.textContent = data.in_watchlist ? "In watchlist" : "Watchlist";
      }
    });
  }
});
