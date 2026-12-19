(() => {
  const host = document.querySelector("#questions");
  const add = document.querySelector("#add-question");
  if (!host || !add) return;
  let count = host.querySelectorAll(".question-editor").length;
  function refresh() {
    host.querySelectorAll(".question-editor").forEach((card, i) => {
      card.querySelector(".question-title b").textContent = `سؤال ${i + 1}`;
      card.querySelector(".remove-question").disabled = host.children.length === 1;
    });
  }
  add.addEventListener("click", () => {
    const index = count++;
    const card = document.createElement("div");
    card.className = "question-editor";
    card.innerHTML = `<div class="question-title"><b>سؤال ${index + 1}</b><button type="button" class="remove-question">حذف</button></div>
      <input name="question[]" required maxlength="300" placeholder="متن سؤال را بنویس...">
      <div class="options-grid">${[0,1,2,3].map((n)=>`<label class="option-input"><span>${["الف","ب","ج","د"][n]}</span><input name="option_${index}[]" required placeholder="گزینه ${n+1}"></label>`).join("")}</div>
      <label class="correct-label">پاسخ صحیح<select name="correct[]" required><option value="0">گزینه اول</option><option value="1">گزینه دوم</option><option value="2">گزینه سوم</option><option value="3">گزینه چهارم</option></select></label>`;
    host.appendChild(card);
    refresh();
  });
  host.addEventListener("click", (event) => {
    const button = event.target.closest(".remove-question");
    if (button && host.children.length > 1) { button.closest(".question-editor").remove(); refresh(); }
  });
  refresh();
})();
