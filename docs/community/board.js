import { firebaseConfig, firebaseEmulators } from "./config.js";

let view;
let initialized;
const el = (id) => view.querySelector('#' + id);
const labels = { tips: "팁·공략", questions: "질문·답변", share: "자유 공유" };
const state = {
  category: "all", query: "", user: null, profile: null, admin: false, checkedAccount: false,
  next: null, article: null, nextComment: null, editing: null, deletion: null,
  feedRequest: 0, articleRequest: 0, commentRequest: 0, accountRequest: 0, writeAfterLogin: false,
};
let board;
let toastTimer;

function add(parent, tag, value = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  parent.append(node);
  return node;
}

function postParts(body) {
  const parts = [];
  let end = 0;
  for (const match of body.matchAll(/https:\/\/[^\s<>"'`]+/gi)) {
    const address = match[0].replace(/[),.;!?}\]、。！？]+$/u, "");
    let url;
    try { url = new URL(address); } catch { continue; }
    if (url.username || url.password || !/\.(?:png|jpe?g|gif|webp|avif)$/i.test(url.pathname)) continue;
    parts.push(body.slice(end, match.index), url);
    end = match.index + address.length;
  }
  parts.push(body.slice(end));
  return parts;
}

function renderPostBody(parent, body) {
  parent.replaceChildren();
  for (const part of postParts(body)) {
    if (typeof part === "string") {
      parent.append(part);
      continue;
    }
    const link = add(parent, "a", "", "post-image");
    link.href = part.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.setAttribute("aria-label", "이미지 원본 열기");
    const image = add(link, "img");
    image.alt = "게시글 첨부 이미지";
    image.loading = "lazy";
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";
    image.addEventListener("error", () => {
      link.textContent = "이미지를 불러오지 못했습니다. 원본 열기";
    }, { once: true });
    image.src = part.href;
  }
}

function time(parent, timestamp) {
  const date = timestamp?.toDate();
  if (!date) return;
  const item = add(parent, "time", new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium" }).format(date));
  item.dateTime = date.toISOString();
}

function category(node, key) {
  node.textContent = labels[key] || "분류";
  node.dataset.category = key;
}

function message(text) {
  clearTimeout(toastTimer);
  const node = el("toast");
  node.textContent = text;
  node.hidden = false;
  toastTimer = setTimeout(() => { node.hidden = true; }, 4600);
}

function formError(form, text) {
  form.querySelector(".form-error").textContent = text;
}

async function submit(form, action) {
  const button = form.querySelector('[type="submit"]');
  if (button.disabled) return;
  formError(form, "");
  button.disabled = true;
  try {
    await action();
  } finally {
    button.disabled = false;
  }
}

function show(id) {
  const dialog = el(id);
  if (!dialog.open) dialog.showModal();
}

function updateAccount() {
  const { user, profile, checkedAccount, admin } = state;
  el("account").disabled = !checkedAccount;
  el("write").disabled = !checkedAccount;
  el("account").textContent = profile?.nickname || (user ? "닉네임 등록" : "Google로 로그인");
  el("identity").hidden = !user;
  el("avatar").textContent = profile?.nickname.charAt(0) || "—";
  el("nickname").textContent = profile?.nickname || "닉네임 미등록";
  const own = user && state.article?.authorId === user.uid;
  el("edit").hidden = !own;
  el("delete").hidden = !state.article || (!own && !admin);
  el("comment-form").querySelector('[type="submit"]').textContent = profile ? "댓글 등록" : user ? "닉네임 등록" : "Google로 로그인";
  el("comment").disabled = !profile;
}

function nicknameDialog() {
  const form = el("nickname-form");
  form.reset();
  formError(form, "");
  show("nickname-dialog");
}

async function login() {
  try {
    await board.login();
  } catch (error) {
    state.writeAfterLogin = false;
    if (error.code !== "auth/popup-closed-by-user" && error.code !== "auth/cancelled-popup-request") {
      message("Google 로그인을 열지 못했습니다. 브라우저 팝업 설정을 확인하고 다시 시도해 주세요.");
    }
  }
}

function author() {
  return { authorId: state.user.uid, authorName: state.profile.nickname };
}

function editor(article = null) {
  state.editing = article;
  const form = el("editor-form");
  form.reset();
  formError(form, "");
  el("editor-title").textContent = article ? "글 수정" : "글쓰기";
  form.elements.category.value = article?.category || (state.category === "all" ? "tips" : state.category);
  form.elements.title.value = article?.title || "";
  form.elements.body.value = article?.body || "";
  show("editor-dialog");
}

async function receiveAccount(user) {
  const request = ++state.accountRequest;
  Object.assign(state, { user, profile: null, admin: false, checkedAccount: false });
  updateAccount();
  try {
    const account = user ? await board.account(user) : {};
    if (request !== state.accountRequest) return;
    Object.assign(state, account, { checkedAccount: true });
    updateAccount();
    if (user && !state.profile && !view.hidden) {
      nicknameDialog();
    } else if (state.profile && state.writeAfterLogin) {
      state.writeAfterLogin = false;
      editor();
    }
    if (state.article) await loadComments();
  } catch {
    if (request === state.accountRequest) message("계정 정보를 불러오지 못했습니다. 페이지를 새로고침해 주세요.");
  }
}

function renderPost(item) {
  const row = add(el("posts"), "li", "", "post");
  const link = add(row, "a", "", "post-link");
  link.href = "#community/" + item.id;
  const headline = add(link, "div");
  category(add(headline, "span", "", "pill"), item.category);
  add(headline, "strong", item.title);
  const info = add(link, "div", "", "post-info");
  add(info, "b", item.authorName);
  time(info, item.createdAt);
  const summary = postParts(item.body).filter((part) => typeof part === "string").join(" ").replace(/\s+/g, " ").trim();
  add(link, "p", summary || "이미지가 있는 글", "excerpt");
}

function status(text, error = false) {
  const note = el("list-status");
  note.textContent = text;
  note.classList.toggle("error", error);
}

async function loadFeed(append = false) {
  if (!board) return;
  const request = ++state.feedRequest;
  const button = el("more");
  button.disabled = true;
  if (!append) {
    el("posts").replaceChildren();
    button.hidden = true;
    status("게시글을 불러오는 중입니다.");
  }
  try {
    const result = state.query
      ? { rows: await board.search(state.category, state.query.toLowerCase().split(/\s+/)), next: null }
      : await board.feed(state.category, append ? state.next : null);
    if (request !== state.feedRequest) return;
    result.rows.forEach(renderPost);
    state.next = result.next;
    button.hidden = !state.next;
    if (state.query) status(`최근 글 120개 내 검색 결과 ${result.rows.length}건`);
    else status(el("posts").children.length ? "" : "등록된 글이 없습니다. 첫 글을 남겨 보세요.");
  } catch {
    if (request === state.feedRequest) status("게시글을 불러오지 못했습니다. 잠시 뒤 검색 버튼을 눌러 다시 시도해 주세요.", true);
  } finally {
    if (request === state.feedRequest) button.disabled = false;
  }
}

function activePost() {
  return /^#\/?community\/([A-Za-z0-9_-]{1,80})$/.exec(location.hash)?.[1] || null;
}

async function openPost(id) {
  const request = ++state.articleRequest;
  try {
    const item = await board.post(id);
    if (view.hidden || request !== state.articleRequest || activePost() !== id) return;
    if (!item) {
      message("삭제됐거나 찾을 수 없는 게시글입니다.");
      el("article-dialog").close();
      history.replaceState(null, "", "#community");
      return;
    }
    state.article = item;
    category(el("article-category"), item.category);
    el("article-title").textContent = item.title;
    renderPostBody(el("article-body"), item.body);
    const meta = el("article-meta");
    meta.textContent = item.authorName + " · ";
    time(meta, item.createdAt);
    el("comment-form").reset();
    formError(el("comment-form"), "");
    updateAccount();
    show("article-dialog");
    await loadComments();
  } catch {
    if (request === state.articleRequest) message("게시글을 열지 못했습니다. 잠시 뒤 다시 시도해 주세요.");
  }
}

function renderComment(item) {
  const row = add(el("comments"), "li", "", "comment");
  const header = add(row, "header");
  add(header, "b", item.authorName);
  time(header, item.createdAt);
  if (state.user?.uid === item.authorId || state.admin) {
    const remove = add(header, "button", "삭제", "quiet danger");
    remove.type = "button";
    remove.addEventListener("click", () => confirmDelete(state.article.id, item.id));
  }
  add(row, "p", item.body);
}

async function loadComments(append = false) {
  if (!state.article) return;
  const request = ++state.commentRequest;
  const id = state.article.id;
  const note = el("comments-status");
  const button = el("more-comments");
  button.disabled = true;
  if (!append) {
    el("comments").replaceChildren();
    button.hidden = true;
    note.textContent = "댓글을 불러오는 중입니다.";
  }
  try {
    const result = await board.comments(id, append ? state.nextComment : null);
    if (request !== state.commentRequest || state.article?.id !== id) return;
    result.rows.forEach(renderComment);
    state.nextComment = result.next;
    button.hidden = !state.nextComment;
    note.textContent = el("comments").children.length ? "" : "아직 댓글이 없습니다.";
  } catch {
    if (request === state.commentRequest) note.textContent = "댓글을 불러오지 못했습니다.";
  } finally {
    if (request === state.commentRequest) button.disabled = false;
  }
}

function confirmDelete(post, comment = null) {
  state.deletion = { post, comment };
  el("delete-message").textContent = comment ? "이 댓글을 삭제합니다." : "게시글과 여기에 달린 댓글이 목록에서 사라집니다.";
  formError(el("delete-form"), "");
  show("delete-dialog");
}

function events() {
  for (const button of view.querySelectorAll("[data-close]")) {
    button.addEventListener("click", () => button.closest("dialog").close());
  }
  el("account").addEventListener("click", () => {
    if (!state.user) login();
    else if (!state.profile) nicknameDialog();
    else el("identity").scrollIntoView({ block: "nearest" });
  });
  el("logout").addEventListener("click", async () => {
    try { state.writeAfterLogin = false; await board.logout(); }
    catch { message("로그아웃하지 못했습니다. 다시 시도해 주세요."); }
  });
  el("write").addEventListener("click", () => {
    if (state.profile) editor();
    else {
      state.writeAfterLogin = true;
      if (state.user) nicknameDialog();
      else login();
    }
  });
  el("nickname-dialog").addEventListener("close", () => { if (!state.profile) state.writeAfterLogin = false; });
  el("nickname-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    submit(form, async () => {
      const nickname = form.elements.nickname.value.trim();
      if (!state.user) return formError(form, "Google로 다시 로그인해 주세요.");
      const uid = state.user.uid;
      try {
        await board.register(uid, nickname);
        if (state.user?.uid !== uid) return;
        state.profile = { nickname };
        updateAccount();
        el("nickname-dialog").close();
        if (state.writeAfterLogin) {
          state.writeAfterLogin = false;
          editor();
        }
      } catch (error) {
        formError(form, error.code === "permission-denied"
          ? "이미 쓰고 있는 닉네임이거나 다른 탭에서 등록했습니다. 다른 닉네임을 써 보세요."
          : "닉네임을 등록하지 못했습니다. 다시 시도해 주세요.");
      }
    });
  });
  el("categories").addEventListener("click", (event) => {
    const tab = event.target.closest("button[data-category]");
    if (!tab || tab.dataset.category === state.category) return;
    state.category = tab.dataset.category;
    for (const button of el("categories").children) button.setAttribute("aria-pressed", String(button === tab));
    loadFeed();
  });
  el("search").addEventListener("submit", (event) => {
    event.preventDefault();
    state.query = el("query").value.trim();
    loadFeed();
  });
  el("query").addEventListener("input", (event) => {
    if (!event.target.value && state.query) {
      state.query = "";
      loadFeed();
    }
  });
  el("more").addEventListener("click", () => loadFeed(true));
  el("article-dialog").addEventListener("close", () => {
    const previous = state.article?.id;
    state.article = null;
    state.articleRequest++;
    state.commentRequest++;
    if (previous && activePost() === previous) history.replaceState(null, "", "#community");
  });
  el("edit").addEventListener("click", () => editor(state.article));
  el("delete").addEventListener("click", () => confirmDelete(state.article.id));
  el("more-comments").addEventListener("click", () => loadComments(true));
  el("editor-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    submit(form, async () => {
      const { category, title, body } = Object.fromEntries(new FormData(form));
      const item = { category, title: title.trim(), body: body.trim() };
      if (item.title.length < 2 || !item.body) return formError(form, "제목과 내용을 확인해 주세요.");
      if (!state.profile) return formError(form, "다시 로그인해 주세요.");
      const edit = state.editing;
      try {
        const id = edit ? edit.id : (await board.newPost(item, author())).id;
        if (edit) await board.editPost(id, item);
        el("editor-dialog").close();
        if (activePost() === id) await Promise.all([loadFeed(), openPost(id)]);
        else {
          loadFeed();
          location.hash = "#community/" + id;
        }
      } catch { formError(form, "글을 저장하지 못했습니다. 작성 내용은 그대로 있습니다."); }
    });
  });
  el("comment-form").addEventListener("submit", (event) => {
    event.preventDefault();
    if (!state.user) { login(); return; }
    if (!state.profile) { nicknameDialog(); return; }
    const form = event.currentTarget;
    submit(form, async () => {
      const body = form.elements.body.value.trim();
      if (!body || !state.article) return formError(form, "댓글 내용을 적어 주세요.");
      try {
        await board.newComment(state.article.id, body, author());
        form.reset();
        await loadComments();
      } catch { formError(form, "댓글을 저장하지 못했습니다. 다시 시도해 주세요."); }
    });
  });
  el("delete-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    submit(form, async () => {
      const { post, comment } = state.deletion;
      try {
        if (comment) await board.deleteComment(post, comment);
        else await board.deletePost(post);
        el("delete-dialog").close();
        if (comment) await loadComments();
        else {
          el("article-dialog").close();
          await loadFeed();
        }
      } catch { formError(form, "삭제하지 못했습니다. 권한과 연결을 확인해 주세요."); }
    });
  });
}

async function mount(root) {
  view = root;
  const response = await fetch(new URL("./board.html", import.meta.url));
  if (!response.ok) throw new Error("Missing board template");
  view.innerHTML = await response.text();
  if (!firebaseConfig) {
    status("게시판 준비 중입니다.");
    return;
  }
  try {
    const { connectBoard } = await import("./firebase-board.js");
    board = connectBoard(firebaseConfig, firebaseEmulators);
    events();
    board.watch(receiveAccount);
    loadFeed();
  } catch { status("게시판 연결을 열지 못했습니다. 잠시 뒤 새로고침해 주세요.", true); }
}

export async function showCommunity(root) {
  initialized ??= mount(root).catch((error) => {
    initialized = null;
    throw error;
  });
  await initialized;
  if (!board || root.hidden) return;
  const post = activePost();
  if (post) {
    if (post !== state.article?.id) await openPost(post);
  } else {
    state.articleRequest++;
    el("article-dialog").close();
  }
}
