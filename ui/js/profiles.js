// profiles.js: the profile chip on the home screen, the profile picker, the
// profile editor (first name, colour, delete) and the code pad that guards
// the admin profile.

(function () {
  'use strict';

  var M = window.maos;
  var $ = M.$;

  var page = $('profiles');
  var title = $('profiles-title');
  var content = $('profiles-content');

  // What the page shows: the picker (both null), the editor (`editing`) or
  // the code pad (`pad`).
  //   editing: { id (null for a new one), name, color, admin, member (a family member's id or ''), from: 'picker' | 'settings' }
  //   pad:     { mode: 'enter' | 'new' | 'confirm', digits, first, onDone, onCancel }
  var editing = null;
  var pad = null;
  var CODE_LENGTH = 4;

  var unlock = null;   // the lock screen asks for the code: { onDone, onCancel, onSwitch }
  function adminUnlocked() { return M.currentProfile().admin && !unlock; }   // already inside: no code

  // -------------------------------------------------------- Home chip ----

  function renderChip() {
    var p = M.currentProfile();
    var a = $('avatar');
    a.style.background = M.profileGradient(p);
    a.innerHTML = M.avatarInner(p);
    $('profile-chip-name').textContent = p.name;
  }
  M.onProfileChange(renderChip);
  M.onProfileChange(function () { M.renderShelf(); });
  // The family came (or changed) while the editor is open: its rows and preview follow, the rest stays as typed.
  M.onProfileChange(function () {
    if (!editing || pad || !$('profile-family')) return;
    $('profile-family').innerHTML = familyRows();
    $('profile-preview').innerHTML = M.avatar(previewProfile(), 'huge');
  });
  $('profile-chip').addEventListener('click', function () { M.haptic(10); M.openProfiles(); });

  // ----------------------------------------------------------- Picker ----

  function renderPicker() {
    pad = null;
    editing = null;
    title.textContent = 'Profil';
    var current = M.currentProfile().id;
    // From the lock screen: the players only (Retour is the admin's code again).
    content.innerHTML = '<div class="profile-row">' + M.profiles().filter(function (p) { return !unlock || !p.admin; }).map(function (p) {
      return '<button class="profile-item' + (p.id === current ? ' current' : '') + '" data-pick="' + p.id + '">' +
        // The admin's lock sits beside its name, off the avatar (design rules: docs/DECISIONS.md, "Design pass").
        '<span class="avatar-wrap">' + M.avatar(p, 'big') + '</span>' +
        '<span class="profile-item-name">' + (p.admin ? '<span class="admin-lock">' + M.ICONS.lock + '</span>' : '') + M.esc(p.name) + '</span></button>';
    }).join('') +
      (adminUnlocked() ? '<button class="profile-item add" data-action="add">' +
        '<span class="avatar big add-avatar"></span><span class="profile-item-name">Ajouter</span></button>' : '') +   // only the admin adds profiles
    '</div>';
  }

  function pick(id) {
    var p = M.profileById(id);
    if (unlock) { if (!p.admin) leaveLock(function (u) { u.onSwitch(); enter(id); }); return; }
    if (p.admin && !adminUnlocked()) {
      askCode(function () { enter(id); }, renderPicker);
      return;
    }
    enter(id);
  }

  function enter(id) {
    var changed = id !== M.currentProfile().id;
    M.switchProfile(id);
    M.closePage(page, true);
    M.sfx.open();
    M.haptic(18);
    if (changed) M.showToast('<span>Bonjour <b>' + M.esc(M.currentProfile().name) + '</b></span>');
  }

  // ----------------------------------------------------------- Editor ----

  function renderEditor() {
    pad = null;
    var isNew = !editing.id;
    var players = M.profiles().filter(function (p) { return !p.admin; }).length;
    title.textContent = isNew ? 'Nouveau profil' : 'Modifier le profil';
    var preview = previewProfile();
    content.innerHTML = '<div class="profile-editor">' +
      '<div id="profile-preview">' + M.avatar(preview, 'huge') + '</div>' +
      '<div class="profile-form">' +
        '<label class="field-label" for="profile-name-input">Prénom</label>' +
        '<input class="text-field" id="profile-name-input" type="text" maxlength="16" autocomplete="off" ' +
          'spellcheck="false" placeholder="Prénom" value="' + M.esc(editing.name) + '">' +
        '<span class="field-label">Couleur</span>' +
        '<div class="swatches">' + Object.keys(M.PROFILE_COLORS).map(function (c) {
          return '<button class="swatch' + (c === editing.color ? ' selected' : '') + '" data-color="' + c + '" ' +
            'aria-label="' + c + '" style="background:' + M.profileGradient({ color: c }) + '"></button>';
        }).join('') + '</div>' +
        '<div id="profile-family">' + familyRows() + '</div>' +
        '<div class="detail-actions">' +
          '<button class="get-btn wide" data-action="save"><span class="get-label">' + (isNew ? 'Créer' : 'Enregistrer') + '</span></button>' +
          (editing.admin
            ? '<button class="pill-btn" data-action="change-code">Changer le code</button>'
            : (!isNew && players > 1 && adminUnlocked() ? '<button class="pill-btn" data-action="delete">Supprimer</button>' : '')) +   // only the admin deletes
        '</div>' +
      '</div></div>';
    var input = $('profile-name-input');
    input.addEventListener('input', function () {
      editing.name = input.value;
      $('profile-preview').innerHTML = M.avatar(previewProfile(), 'huge');
    });
    input.addEventListener('keydown', function (e) { if (e.key === 'Enter') save(); });
  }

  function edit(profile, from) {
    editing = profile
      ? { id: profile.id, name: profile.name, color: profile.color, admin: !!profile.admin, member: profile.member || '', from: from }
      : { id: null, name: '', color: unusedColor(), admin: false, member: '', from: from };
    M.refreshFamily();                   // the family as the server has it now (renders again if it changed)
    renderEditor();
  }

  function previewProfile() {
    return { name: editing.name || '?', color: editing.color, member: editing.member };
  }

  // The family (docs/MEMBERS.md), with a server that has members: the admin
  // links the profile to one (Membre); a linked profile picks the picture its
  // member wears among theirs (Avatar), for every console.
  function familyRows() {
    var members = M.family().members;
    var html = '';
    if (members.length && adminUnlocked()) {
      var linked = M.memberById(editing.member);
      html += '<span class="field-label">Membre de la famille' + (linked ? ' : ' + M.esc(linked.name) : '') + '</span>' +
        '<div class="member-choices">' +
          '<button class="member-choice none' + (!linked ? ' selected' : '') + '" data-member="" aria-label="Aucun">–</button>' +
          members.map(function (m) {
            return '<button class="member-choice' + (linked === m ? ' selected' : '') + '" data-member="' + M.esc(m.id) + '" aria-label="' + M.esc(m.name) + '">' +
              M.avatar({ name: m.name, color: m.color, member: m.id }, '') + '</button>';
          }).join('') +
        '</div>';
    }
    var member = M.memberById(editing.member);
    var choices = member ? M.memberAvatars(member) : [];
    if (member && editing.id && M.profileById(editing.id) && M.profileById(editing.id).member === member.id && choices.length) {
      html += '<span class="field-label">Avatar</span><div class="member-choices">' +
        '<button class="member-choice none' + (!member.avatar ? ' selected' : '') + '" data-wear="" aria-label="Initiale">' + M.esc(M.profileInitial(previewProfile())) + '</button>' +
        choices.map(function (id) {
          return '<button class="member-choice' + (member.avatar === id ? ' selected' : '') + '" data-wear="' + M.esc(id) + '">' +
            '<span class="avatar"><img alt="" src="' + M.esc(M.avatarSrc(id)) + '"></span></button>';
        }).join('') +
      '</div>';
    }
    return html;
  }

  // A new profile gets a colour nobody uses yet, if there is one.
  function unusedColor() {
    var used = M.profiles().map(function (p) { return p.color; });
    return Object.keys(M.PROFILE_COLORS).filter(function (c) { return used.indexOf(c) === -1; })[0] || 'blue';
  }

  function save() {
    var name = editing.name.trim();
    if (!name) {
      M.showToast('<span>Il manque le <b>prénom</b></span>');
      $('profile-name-input').focus();
      return;
    }
    // Two profiles never share a first name (ignoring case and accents).
    var key = sameName(name);
    var taken = M.profiles().some(function (p) { return p.id !== editing.id && sameName(p.name) === key; });
    if (taken) {
      M.showToast('<span><b>' + M.esc(name) + '</b> est déjà pris</span>');
      $('profile-name-input').focus();
      return;
    }
    var isNew = !editing.id;
    var from = editing.from;
    var p = M.saveProfile(editing.member ? { id: editing.id, name: name, color: editing.color, member: editing.member }
                                         : { id: editing.id, name: name, color: editing.color, member: '' });
    M.sfx.toggle();
    M.haptic(15);
    if (isNew && from === 'picker') {   // a new player plays right away: back home
      M.switchProfile(p.id);
      done(true);
      M.showToast('<span>Bonjour <b>' + M.esc(p.name) + '</b></span>');
      return;
    }
    done(from === 'settings');
  }

  // Combining accents (U+0300 to U+036F), split off the letters by normalize('NFD').
  var ACCENTS = new RegExp('[' + String.fromCharCode(0x300) + '-' + String.fromCharCode(0x36f) + ']', 'g');
  function sameName(name) {
    return name.trim().toLowerCase().normalize('NFD').replace(ACCENTS, '');
  }

  function remove() {
    var p = M.profileById(editing.id);
    var from = editing.from;
    M.deleteProfile(p.id);
    M.sfx.back();
    M.showToast('<span>Profil <b>' + M.esc(p.name) + '</b> supprimé</span>');
    done(from === 'settings');
  }

  // Leave the editor: close the page, or go back to the picker.
  function done(close) {
    document.activeElement && document.activeElement.blur();   // hide the keyboard
    editing = null;
    if (close) M.closePage(page, true);
    else renderPicker();
  }

  // --------------------------------------------------------- Code pad ----
  // 'enter': type the admin code. 'new' then 'confirm': choose a code (first
  // time, or "Changer le code"), typed twice.

  // Ask for the admin code, or have one chosen if there is none yet.
  function askCode(onDone, onCancel) {
    openPad(M.hasAdminCode() ? 'enter' : 'new', onDone, onCancel);
  }

  function openPad(mode, onDone, onCancel) {
    document.activeElement && document.activeElement.blur();
    pad = { mode: mode, digits: '', first: null, onDone: onDone, onCancel: onCancel };
    renderPad();
  }

  var PAD_TITLES = {
    enter: 'Code',
    new: 'Choisir un code',
    confirm: 'Confirmer le code',
  };

  function renderPad() {

    title.textContent = 'Profil admin';
    var keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', 'del'];
    content.innerHTML = '<div class="code-pad">' +
      '<div class="code-info">' +
        '<h2 class="code-title">' + PAD_TITLES[pad.mode] + '</h2>' +
        '<div class="code-dots" id="code-dots">' + dots() + '</div>' +
        (unlock ? '<button class="pill-btn" data-action="switch">Changer de profil</button>' : '') +   // no code needed to play
      '</div>' +
      '<div class="code-keys">' + keys.map(function (k) {
        if (!k) return '<span></span>';
        if (k === 'del') return '<button class="code-key del" data-key="del" aria-label="Effacer">' + M.ICONS.back + '</button>';
        return '<button class="code-key" data-key="' + k + '">' + k + '</button>';
      }).join('') + '</div>' +
    '</div>';
  }

  function dots() {
    var html = '';
    for (var i = 0; i < CODE_LENGTH; i++) html += '<i' + (i < pad.digits.length ? ' class="on"' : '') + '></i>';
    return html;
  }

  function padKey(k) {
    if (k === 'del') {
      pad.digits = pad.digits.slice(0, -1);
    } else if (pad.digits.length < CODE_LENGTH) {
      pad.digits += k;
    }
    M.sfx.select();
    M.haptic(8);
    $('code-dots').innerHTML = dots();
    if (pad.digits.length === CODE_LENGTH) setTimeout(padComplete, 150);   // let the last dot show
  }

  function padComplete() {
    if (!pad || pad.digits.length !== CODE_LENGTH) return;
    var code = pad.digits;
    if (pad.mode === 'enter') {
      if (M.checkAdminCode(code)) { finishPad(); return; }
      padError('Code incorrect');
    } else if (pad.mode === 'new') {
      pad.first = code;
      pad.mode = 'confirm';
      pad.digits = '';
      renderPad();
    } else if (code === pad.first) {
      M.setAdminCode(code);
      M.showToast('<span>Code <b>enregistré</b></span>');
      finishPad();
    } else {
      padError('Les deux codes ne sont pas pareils');
      pad.mode = 'new';
      pad.first = null;
      setTimeout(function () { if (pad) renderPad(); }, 420);   // unless back was pressed meanwhile
    }
  }

  function padError(message) {
    var el = $('code-dots');
    el.classList.remove('shake');
    void el.offsetWidth;                 // restart the animation
    el.classList.add('shake');
    M.haptic(40);
    M.showToast('<span>' + message + '</span>');
    pad.digits = '';
    setTimeout(function () { if (pad) $('code-dots').innerHTML = dots(); }, 400);
  }

  function finishPad() {
    var onDone = pad.onDone;
    pad = null;
    onDone();
  }

  function cancelPad() {
    var onCancel = pad.onCancel;
    pad = null;
    M.sfx.back();
    onCancel();
  }

  // ------------------------------------------------------------- Taps ----

  content.addEventListener('click', function (e) {
    var key = e.target.closest('[data-key]');
    if (key && pad) { padKey(key.getAttribute('data-key')); return; }
    var p = e.target.closest('[data-pick]');
    if (p) { pick(p.getAttribute('data-pick')); return; }
    var swatch = e.target.closest('[data-color]');
    if (swatch) {
      editing.color = swatch.getAttribute('data-color');
      M.sfx.select();
      var all = content.querySelectorAll('.swatch');
      for (var i = 0; i < all.length; i++) all[i].classList.toggle('selected', all[i] === swatch);
      $('profile-preview').innerHTML = M.avatar(previewProfile(), 'huge');
      return;
    }
    var member = e.target.closest('[data-member]');
    if (member && editing) {
      editing.member = member.getAttribute('data-member');
      var m = M.memberById(editing.member);
      if (m && !editing.name.trim()) { editing.name = m.name.slice(0, 16); editing.color = M.PROFILE_COLORS[m.color] ? m.color : editing.color; }
      M.sfx.select();
      renderEditor();
      return;
    }
    var wear = e.target.closest('[data-wear]');
    if (wear && editing) {
      M.wearAvatar(editing.member, wear.getAttribute('data-wear'));
      M.sfx.select();
      M.haptic(10);
      renderEditor();
      return;
    }
    var action = e.target.closest('[data-action]');
    if (!action) return;
    var a = action.getAttribute('data-action');
    if (a === 'switch') { M.sfx.select(); renderPicker(); }
    else if (a === 'add') { M.sfx.select(); edit(null, 'picker'); }
    else if (a === 'save') save();
    else if (a === 'delete') { if (!M.confirmFirst(action)) remove(); }
    else if (a === 'change-code') {
      M.sfx.select();
      var keep = editing;
      openPad('new', function () { editing = keep; renderEditor(); }, function () { editing = keep; renderEditor(); });
    }
  });

  // ------------------------------------------------------------ Entry ----

  M.openProfiles = function () {
    renderPicker();
    M.openPage(page);
  };
  // From Settings: edit one profile (or create one with null). Only the admin
  // edits other profiles or creates one; a player edits only their own.
  M.editProfile = function (id) {
    var p = id ? M.profileById(id) : null;
    if (!adminUnlocked() && (!p || p.id !== M.currentProfile().id)) return;
    edit(p, 'settings');
    M.openPage(page);
  };
  // Unlocking the console while in the admin profile: the code pad opens
  // above the lock screen. Someone else changes profile there, without the
  // code (onSwitch, just before the player they chose comes in).
  M.askAdminUnlock = function (onDone, onCancel, onSwitch) {
    unlock = { onDone: onDone, onCancel: onCancel, onSwitch: onSwitch };
    page.classList.add('over-lock');
    unlockPad();
    M.openPage(page);
    M.padSettle();                       // a controller's ring, on the first key
  };
  function unlockPad() {
    openPad('enter', function () { leaveLock(function (u) { u.onDone(); }); }, function () { leaveLock(function (u) { u.onCancel(); }); });
  }
  function leaveLock(then) {
    var u = unlock;
    unlock = null;
    M.closePage(page, true);
    setTimeout(function () { page.classList.remove('over-lock'); }, 280);
    then(u);
  }
  M.isUnlockPadOpen = function () { return M.isOpen(page) && page.classList.contains('over-lock'); };
  M.isProfilesOpen = function () { return M.isOpen(page); };
  M.profilesBack = function () {
    if (pad) { cancelPad(); return; }
    if (unlock) { M.sfx.back(); unlockPad(); return; }   // the players, over the lock: the code again
    if (editing && editing.from === 'picker') { M.sfx.back(); done(false); return; }
    editing = null;
    M.closePage(page);
  };
  M.setupBackButton('profiles-back', M.profilesBack);

  renderChip();
})();
