import { initializeApp } from "https://www.gstatic.com/firebasejs/13.4.0/firebase-app.js";
import {
  connectAuthEmulator, getAuth, getIdTokenResult, GoogleAuthProvider, onAuthStateChanged, signInWithPopup, signOut,
} from "https://www.gstatic.com/firebasejs/13.4.0/firebase-auth.js";
import {
  addDoc, collection, connectFirestoreEmulator, deleteDoc, doc, getDoc, getDocs, getFirestore,
  limit, orderBy, query, serverTimestamp, startAfter, updateDoc, where, writeBatch,
} from "https://www.gstatic.com/firebasejs/13.4.0/firebase-firestore.js";

export function connectBoard(config, emulators) {
  const app = initializeApp(config);
  const auth = getAuth(app);
  const db = getFirestore(app);
  if (emulators && ["localhost", "127.0.0.1"].includes(location.hostname)) {
    connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });
    connectFirestoreEmulator(db, "127.0.0.1", 8080);
  }

  function row(snapshot) {
    return { ...snapshot.data(), id: snapshot.id };
  }

  async function page(source, filters, size, after) {
    const results = await getDocs(query(source, ...filters, orderBy("createdAt", "desc"),
      ...(after ? [startAfter(after)] : []), limit(size + 1)));
    const shown = results.docs.slice(0, size);
    return { rows: shown.map(row), next: results.size > size ? shown.at(-1) : null };
  }

  return {
    watch: (callback) => onAuthStateChanged(auth, callback),
    login: () => signInWithPopup(auth, new GoogleAuthProvider()),
    logout: () => signOut(auth),
    async account(user) {
      const [profile, token] = await Promise.all([
        getDoc(doc(db, "profiles", user.uid)), getIdTokenResult(user),
      ]);
      return { profile: profile.data() || null, admin: token.claims.boardAdmin === true };
    },
    register(uid, nickname) {
      const nicknameKey = nickname.toLowerCase();
      const batch = writeBatch(db);
      batch.set(doc(db, "profiles", uid), { nickname, nicknameKey, createdAt: serverTimestamp() });
      batch.set(doc(db, "nicknames", nicknameKey), { uid });
      return batch.commit();
    },
    feed(category, after) {
      const filters = category === "all" ? [] : [where("category", "==", category)];
      return page(collection(db, "posts"), filters, 15, after);
    },
    async search(category, terms) {
      const filters = category === "all" ? [] : [where("category", "==", category)];
      const result = await getDocs(query(collection(db, "posts"), ...filters, orderBy("createdAt", "desc"), limit(120)));
      return result.docs.map(row).filter((item) => {
        const text = [item.title, item.body, item.authorName].join(" ").toLowerCase();
        return terms.every((term) => text.includes(term));
      });
    },
    async post(id) {
      const snapshot = await getDoc(doc(db, "posts", id));
      return snapshot.exists() ? row(snapshot) : null;
    },
    newPost(item, author) {
      return addDoc(collection(db, "posts"), { ...item, ...author, createdAt: serverTimestamp(), updatedAt: serverTimestamp() });
    },
    editPost(id, item) {
      return updateDoc(doc(db, "posts", id), { ...item, updatedAt: serverTimestamp() });
    },
    deletePost: (id) => deleteDoc(doc(db, "posts", id)),
    comments: (id, after) => page(collection(db, "posts", id, "comments"), [], 20, after),
    newComment(id, body, author) {
      return addDoc(collection(db, "posts", id, "comments"), { body, ...author, createdAt: serverTimestamp() });
    },
    deleteComment: (id, comment) => deleteDoc(doc(db, "posts", id, "comments", comment)),
  };
}
