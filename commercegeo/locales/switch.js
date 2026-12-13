// Both views use the same evaluated data. Only the displayed text changes.
const dictionary = new Map(Object.entries(JSON.parse(document.getElementById("translations").textContent)));
const choiceKey = "commercegeo.language";
let english = true;
const bi = (zh, en) => english ? en : zh;
const translate = value => english ? (dictionary.get(value) ?? value) : value;
const langLink = path => {
  const [base, fragment] = path.split("#");
  return base + "?lang=" + bi("zh", "en") + (fragment ? "#" + fragment : "");
};
function bindLanguage(redraw) {
  const staticText = [...document.querySelectorAll("[data-en]")].map(node => [node,node.textContent]);
  const accessible = [...document.querySelectorAll("[data-aria-en]")].map(node=>[node,node.getAttribute("aria-label")]);
  const links = [...document.querySelectorAll('a[href*=".html"]')].map(a=>[a,a.getAttribute("href")]);
  const controls = document.querySelectorAll(".language button");
  function apply(lang, userChoice) {
    english = lang === "en";
    document.documentElement.lang = bi("zh-CN", "en");
    for(const [node, zh] of staticText) node.textContent=bi(zh,node.dataset.en);
    for(const [node, zh] of accessible) node.setAttribute("aria-label",bi(zh,node.dataset.ariaEn));
    for(const [link, path] of links) link.setAttribute("href",langLink(path));
    for(const button of controls) button.setAttribute("aria-pressed",String(button.dataset.lang===lang));
    if(userChoice) {
      try { localStorage.setItem(choiceKey, lang); } catch {} // File URLs can restrict storage.
      try {
        const url=new URL(location.href);
        url.searchParams.set("lang",lang);
        history.replaceState(null,"",url);
      } catch {} // Navigation links still carry the selected language.
    }
    redraw();
  }
  function loadPreference() {
    let lang=new URLSearchParams(location.search).get("lang");
    if(!["zh","en"].includes(lang)){
      try { lang=localStorage.getItem(choiceKey); } catch {}
    }
    apply(lang==="zh"?"zh":"en",false);
  }
  for(const button of controls) button.onclick=()=>apply(button.dataset.lang,true);
  window.addEventListener("pageshow",evt=>{if(evt.persisted)loadPreference()});
  loadPreference();
}
