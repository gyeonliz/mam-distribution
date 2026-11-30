/* 승급표는 위키와 함께 배포하는 기본 설정 스냅샷을 사용한다. */
(() => {
  'use strict';
  const data = window.MAMTierCatalog;
  if (!data) return;
  const stages = ['기초', 'LV', 'MV', 'HV', 'EV', 'IV', 'LuV'];
  const numerals = ['0','I','II','III','IV','V','VI','VII','VIII','IX','X','XI','XII'];
  const number = n => numerals[n] || String(n);
  const safe = s => String(s ?? '').replace(/[&<>"']/g, ch => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[ch]);
  const normalize = s => s.toLowerCase().replace(/\s+/g, '');

  function levelRanges(levels) {
    const spans = [];
    for (const n of levels) {
      const last = spans[spans.length - 1];
      if (last && last[1] + 1 === n) last[1] = n;
      else spans.push([n, n]);
    }
    return spans.map(([a, b]) => a === b ? number(a) : number(a)+'–'+number(b)).join(', ');
  }

  function spellProgression(levels) {
    const result = [];
    for (let i = 0; i < stages.length; i++) {
      const ranks = levelRanges(levels[i]);
      if (!ranks) continue;
      const last = result[result.length - 1];
      if (last && last.ranks === ranks && last.end === i-1) last.end = i;
      else result.push({start:i, end:i, ranks});
    }
    return result.map(({start,end,ranks}) =>
      stages[start]+(start === end ? '' : '–'+stages[end])+' · '+ranks).join('<br>');
  }

  const entries = [
    ...data.iron.map(r => {
      const first = r.levels.findIndex(levels => levels.length > 0);
      return {...r, kind:'iron', category:'아이언스 주문', track:r.track || '마법', stage:first < 0 ? null : first};
    }),
    ...data.ars.map(r => ({...r, kind:'ars', category:'아르스 글리프', track:r.track || '마법'})),
    ...data.equipment.map(r => ({...r, kind:'equipment'}))
  ];
  for (const row of entries) row.search = normalize([row.name,row.id,row.item || '',row.category,row.school || ''].join(' '));
  const kinds = [['all','모두'],['iron','아이언스 주문'],['ars','아르스 글리프'],['equipment','장비']];
  const equipmentCategories = [...new Set(data.equipment.map(r => r.category))].sort((a,b) => a.localeCompare(b,'ko'));
  const options = pairs => pairs.map(([v,t]) => '<option value="'+safe(v)+'">'+safe(t)+'</option>').join('');

  function mount(root, params) {
    root.innerHTML = '<div class="tier-controls"><label>승급 단계<select name="stage">'+
      options([['any','전체 단계'],...stages.map((name,i) => [i,name])])+'</select></label>'+
      '<label>분류<select name="kind">'+options(kinds)+'</select></label>'+
      '<label hidden>장비 종류<select name="category">'+options([['','전체 장비'],...equipmentCategories.map(c => [c,c])])+'</select></label>'+
      '<label class="tier-query">이름 또는 ID<input name="query" type="search" placeholder="마법 미사일, 다이아몬드 검" autocomplete="off"></label></div>'+
      '<label class="tier-new"><input name="new" type="checkbox"> 이 단계에서 새로 열리는 항목만</label>'+
      '<p class="tier-status" role="status"></p><button class="tier-broaden" type="button" hidden>전체 단계·분류에서 찾기</button>'+
      '<div class="tier-results"></div><button class="tier-more" type="button" hidden>더 보기</button>';
    const stage = root.querySelector('[name="stage"]');
    const kind = root.querySelector('[name="kind"]');
    const category = root.querySelector('[name="category"]');
    const query = root.querySelector('[name="query"]');
    const newOnly = root.querySelector('[name="new"]');
    const status = root.querySelector('[role="status"]');
    const results = root.querySelector('.tier-results');
    const more = root.querySelector('.tier-more');
    const broaden = root.querySelector('.tier-broaden');
    query.value = params.get('q') || '';
    stage.value = query.value ? 'any' : '0';
    kind.value = kinds.some(([key]) => key === params.get('kind')) ? params.get('kind') : (query.value ? 'all' : 'iron');
    let limit = 40;

    function show() {
      const selected = stage.value === 'any' ? null : Number(stage.value);
      const words = query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      category.parentElement.hidden = kind.value !== 'equipment';
      newOnly.parentElement.hidden = selected === null;
      const newlyUnlocked = selected !== null && newOnly.checked;
      const spellLevels = row => newlyUnlocked && selected > 0
        ? row.levels[selected].filter(n => !row.levels[selected-1].includes(n)) : row.levels[selected];
      const rows = entries.filter(row => {
        if (kind.value !== 'all' && row.kind !== kind.value) return false;
        if (kind.value === 'equipment' && category.value && row.category !== category.value) return false;
        if (!words.every(w => row.search.includes(normalize(w)))) return false;
        if (selected === null) return true;
        if (row.kind === 'iron') return spellLevels(row).length > 0;
        return row.stage !== null && (newlyUnlocked ? row.stage === selected : row.stage <= selected);
      });
      const visible = rows.slice(0,limit);
      status.textContent = rows.length ? '조회 결과 '+rows.length.toLocaleString('ko-KR')+'개 · '+visible.length.toLocaleString('ko-KR')+'개 표시' :
        '선택한 조건에 맞는 항목이 없습니다.';
      broaden.hidden = rows.length > 0 || !query.value.trim() || (selected === null && kind.value === 'all');
      const body = visible.map(row => {
        const detail = row.kind === 'iron' ? (selected === null ? spellProgression(row.levels) : levelRanges(spellLevels(row))) :
          safe(row.action || '조합 주문에 넣어 시전');
        const stageText = row.stage === null ? '미개방' : safe(row.track)+' · '+stages[row.stage];
        const categoryText = row.kind === 'iron' && row.school ? row.school+' 학파' : row.category;
        return '<tr><td><strong>'+safe(row.name)+'</strong><small>'+safe(categoryText)+' · '+safe(row.id)+'</small></td>'+
          '<td>'+stageText+'</td><td>'+(detail || '미개방')+(row.note ? '<small>'+safe(row.note)+'</small>' : '')+'</td></tr>';
      }).join('');
      results.innerHTML = body ? '<div class="tbl"><table class="tier-table"><thead><tr><th scope="col">이름</th><th scope="col">최초 단계</th><th scope="col">주문 레벨 · 장비 용도</th></tr></thead><tbody>'+body+'</tbody></table></div>' : '';
      more.hidden = rows.length <= limit;
    }
    for (const control of [stage,kind,category,newOnly]) control.addEventListener('change', () => { limit = 40; show(); });
    query.addEventListener('input', () => { limit = 40; show(); });
    broaden.addEventListener('click', () => { stage.value = 'any'; kind.value = 'all'; limit = 40; show(); });
    more.addEventListener('click', () => { limit += 40; show(); });
    show();
  }
  window.MAMTierGuide = {mount, searchText:entries.map(r => [r.name,r.id,r.item || ''].join(' ')).join(' ')};
})();
