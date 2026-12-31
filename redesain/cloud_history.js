const accountButton = document.createElement('button');
accountButton.type = 'button';
accountButton.className = 'cloud-account';
accountButton.textContent = 'Akun';
document.querySelector('.main-content header').append(accountButton);

const accountDialog = document.createElement('dialog');
accountDialog.innerHTML = `
  <button class="round" type="button" style="float:right" aria-label="Tutup">×</button>
  <h3>Akun FIN RAG</h3>
  <p id="cloudState" role="status">Menghubungkan Supabase…</p>
  <div id="cloudCredentials" hidden>
    <label>Email <input type="email" autocomplete="username" required></label>
    <label>Kata sandi <input type="password" autocomplete="current-password" required></label>
    <div class="row">
      <button class="pill-btn" type="button" data-auth="login">Masuk</button>
      <button class="pill-btn" type="button" data-auth="signup">Daftar</button>
    </div>
  </div>
  <button class="pill-btn" type="button" data-auth="logout" hidden>Keluar</button>
`;
document.body.append(accountDialog);
const state = accountDialog.querySelector('#cloudState');
const credentials = accountDialog.querySelector('#cloudCredentials');
const email = credentials.querySelector('[type=email]');
const password = credentials.querySelector('[type=password]');
const logout = accountDialog.querySelector('[data-auth=logout]');
accountButton.onclick = () => accountDialog.showModal();
accountDialog.querySelector('.round').onclick = () => accountDialog.close();
accountDialog.addEventListener('close', () => { password.value = ''; });

async function connectCloudHistory() {
  const response = await fetch('/api/cloud-config');
  if (!response.ok) throw new Error('Supabase belum dikonfigurasi.');
  const {url, publishableKey} = await response.json();
  const {createClient} = await import('https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm');
  const client = createClient(url, publishableKey);
  let generation = 0;
  let owner;
  let initialized = false;

  const cloud = {
    session: null,
    showAccount() {
      if (!accountDialog.open) accountDialog.showModal();
    },
    async save(chatKey, turn, context) {
      const {error} = await client.from('chat_turns').insert({
        id: crypto.randomUUID(),
        chat_id: chatKey.slice(chatPrefix.length),
        question: turn.question,
        source_ids: turn.sourceIds,
        answer: turn.data,
        context_question: context,
      });
      if (error) throw error;
    },
    async remove(chatKey) {
      const {error} = await client.from('chat_turns').delete().eq('chat_id', chatKey.slice(chatPrefix.length));
      if (error) throw error;
    },
  };
  window.finragCloud = cloud;

  async function refreshSession(session) {
    cloud.session = session;
    const user = session?.user ?? null;
    credentials.hidden = !!user;
    logout.hidden = !user;
    state.textContent = user ? 'Masuk sebagai ' + user.email : 'Masuk untuk menyimpan dan melanjutkan riwayat chat. Chat tanpa login tidak disimpan.';
    if (initialized && owner === user?.id) return;
    if (initialized) {
      chats.clear();
      newQuery();
    }
    initialized = true;
    owner = user?.id;
    const current = ++generation;
    if (!user) return;

    const restored = new Map();
    const limit = 200;
    for (let offset = 0; ; offset += limit) {
      const {data, error} = await client.from('chat_turns').select(
        'chat_id,question,source_ids,answer,context_question,created_at'
      ).order('created_at').order('id').range(offset, offset + limit - 1);
      if (current !== generation) return;
      if (error) {
        state.textContent = 'Riwayat belum dapat dimuat. Coba muat ulang halaman.';
        $('ragStatus').textContent = state.textContent;
        return;
      }
      for (const record of data) {
        const key = chatPrefix + record.chat_id;
        const chat = restored.get(key) || {turns: []};
        chat.turns.push({question: record.question, sourceIds: record.source_ids, data: record.answer});
        chat.context = record.context_question;
        chat.updated = Date.parse(record.created_at);
        restored.set(key, chat);
      }
      if (data.length < limit) break;
    }
    for (const [key, chat] of restored) {
      if (!chats.has(key)) chats.set(key, chat);
    }
    renderHistory();
  }

  async function changeAccount(action) {
    if ($('newChat').disabled) {
      state.textContent = 'Tunggu sampai permintaan chat selesai.';
      return;
    }
    if (action !== 'logout' && (!email.reportValidity() || !password.reportValidity())) return;
    const buttons = [...accountDialog.querySelectorAll('[data-auth]')];
    buttons.forEach(button => { button.disabled = true; });
    try {
      if (action === 'logout') {
        const {error} = await client.auth.signOut();
        if (error) throw error;
        return;
      }
      const input = {email: email.value.trim(), password: password.value};
      if (action === 'signup') {
        const {data, error} = await client.auth.signUp({
          ...input, options: {emailRedirectTo: location.origin + '/chat'},
        });
        if (error) throw error;
        if (!data.session) state.textContent = 'Cek email untuk mengonfirmasi akun.';
      } else {
        const {error} = await client.auth.signInWithPassword(input);
        if (error) throw error;
        accountDialog.close();
      }
    } catch {
      state.textContent = 'Permintaan akun gagal. Periksa data akun atau coba lagi.';
    } finally {
      password.value = '';
      buttons.forEach(button => { button.disabled = false; });
    }
  }

  accountDialog.querySelectorAll('[data-auth]').forEach(button => {
    button.onclick = () => changeAccount(button.dataset.auth);
  });
  client.auth.onAuthStateChange((_event, session) => {
    setTimeout(() => refreshSession(session), 0);
  });
}

connectCloudHistory().catch(error => {
  state.textContent = error.message === 'Supabase belum dikonfigurasi.'
    ? error.message : 'Gagal menghubungkan layanan akun.';
});
