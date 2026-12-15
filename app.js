/* 내집마련 진단기 — 계산 엔진 + UI (2026.12 기준, 외부 전송 없음) */
(function () {
  'use strict';

  /* ------------------------------------------------------------------ */
  /* 유틸                                                               */
  /* ------------------------------------------------------------------ */
  const $ = (id) => document.getElementById(id);
  const nf = new Intl.NumberFormat('ko-KR');
  const won = (n) => nf.format(Math.round(n));
  const man = (n) => nf.format(Math.round(n / 10000) * 1); // 원 → 만원 표기용(반올림 없음)
  const toMan = (n) => nf.format(Math.round(n / 10000));
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

  function parseDate(value) {
    if (!value) return null;
    const [y, m, d] = value.split('-').map(Number);
    if (!y || !m || !d) return null;
    const dt = new Date(y, m - 1, d);
    return isNaN(dt.getTime()) ? null : dt;
  }

  /** from ≤ to 까지 만 나이(연 단위, 생일 미도래면 -1) */
  function fullYears(from, to) {
    if (!from || !to || to < from) return 0;
    let y = to.getFullYear() - from.getFullYear();
    const beforeBirthday =
      to.getMonth() < from.getMonth() ||
      (to.getMonth() === from.getMonth() && to.getDate() < from.getDate());
    if (beforeBirthday) y -= 1;
    return Math.max(0, y);
  }

  function fullMonths(from, to) {
    if (!from || !to || to < from) return 0;
    let m = (to.getFullYear() - from.getFullYear()) * 12 + (to.getMonth() - from.getMonth());
    if (to.getDate() < from.getDate()) m -= 1;
    return Math.max(0, m);
  }

  function addYears(date, years) {
    const d = new Date(date.getTime());
    d.setFullYear(d.getFullYear() + years);
    return d;
  }

  function wonToKorean(n) {
    if (!n) return '0원';
    const eok = Math.floor(n / 100000000);
    const manwon = Math.round((n % 100000000) / 10000);
    if (eok && manwon) return `${nf.format(eok)}억 ${nf.format(manwon)}만원`;
    if (eok) return `${nf.format(eok)}억원`;
    return `${nf.format(manwon)}만원`;
  }

  /* ------------------------------------------------------------------ */
  /* 1. 청약 가점 (별표 1)                                              */
  /* ------------------------------------------------------------------ */
  const HOMELESS = [
    [15, 32], [14, 30], [13, 28], [12, 26], [11, 24], [10, 22], [9, 20], [8, 18],
    [7, 16], [6, 14], [5, 12], [4, 10], [3, 8], [2, 6], [1, 4], [0, 2],
  ];

  function homelessScore(years) {
    for (const [y, s] of HOMELESS) if (years >= y) return s;
    return 0;
  }

  function dependentScore(count) {
    return Math.min(35, 5 + 5 * Math.max(0, Math.floor(count)));
  }

  /** 주택청약종합저축 가입개월 → 점수 (6개월 미만 1점 … 15년 이상 17점) */
  function accountScore(months) {
    if (months < 6) return 1;
    const years = Math.floor(months / 12);
    return Math.min(17, 2 + years); // 6개월~1년 2점, 1년 3점 …
  }

  /**
   * @returns {{eligible:boolean, gender?:string, age:number, homelessStart:Date|null,
   * homelessYears:number, homelessScore:number, dependentScore:number,
   * accountMonths:number, accountScore:number, spouseBonus:number, total:number}}
   */
  function calcScore(input) {
    const base = parseDate(input.base) || new Date();
    const birth = parseDate(input.birth);
    const marriage = parseDate(input.marriage);
    const disposal = parseDate(input.disposal);
    const account = parseDate(input.account);
    const spouseAccount = parseDate(input.spouseAccount);

    const age = birth ? fullYears(birth, base) : 0;
    const isMinorUnmarried = birth ? age < 30 && !marriage : false;
    const ownsHouse = !!input.ownsHouse;

    // 무주택기간 기산일: 만 30세가 되는 날, 30세 전 혼인이면 혼인신고일
    let start = null;
    if (birth) {
      const thirty = addYears(birth, 30);
      start = marriage && marriage < thirty ? marriage : thirty;
      if (disposal && disposal > start) start = disposal;
    }

    const homelessYears = start ? fullYears(start, base) : 0;
    const homelessPts = start && !isMinorUnmarried && !ownsHouse ? homelessScore(homelessYears) : 0;

    const dependentPts = dependentScore(input.dependents);
    const accountMonths = account ? fullMonths(account, base) : 0;
    const accountPts = account ? accountScore(accountMonths) : 0;

    // 배우자 통장: 가입기간의 50%로 산정한 점수, 최대 3점, 합계 17점 상한
    let spouseBonus = 0;
    if (spouseAccount) {
      const spouseMonths = Math.floor(fullMonths(spouseAccount, base) / 2);
      spouseBonus = Math.min(3, spouseDaysSafeScore(spouseMonths));
    }
    const accountTotal = Math.min(17, accountPts + spouseBonus);

    return {
      age,
      isMinorUnmarried,
      ownsHouse,
      homelessStart: start,
      homelessYears,
      homelessScore: homelessPts,
      dependentScore: dependentPts,
      accountMonths,
      accountScore: accountPts,
      spouseBonus,
      accountTotal,
      total: homelessPts + dependentPts + accountTotal,
    };
  }

  // 6개월 미만도 배우자 통장은 1점부터 시작하므로 0개월은 0점 처리
  function spouseDaysSafeScore(months) {
    if (months <= 0) return 0;
    return accountScore(months);
  }

  function scoreBand(total) {
    if (total >= 75) return { label: '최상위권', cls: 'good', note: '전국 인기 단지도 노려볼 수 있는 점수입니다. 특별공급과 비교해 전략을 세워 보세요.' };
    if (total >= 65) return { label: '수도권 인기 단지 당첨권', cls: 'good', note: '최근 수도권 인기 단지의 가점 커트라인은 대체로 60점대 중반~70점대입니다.' };
    if (total >= 55) return { label: '수도권 외곽·중형 가능권', cls: '', note: '수도권 외곽이나 중형 평형에서 충분히 승부할 수 있는 구간입니다.' };
    if (total >= 45) return { label: '경쟁력 보통', cls: '', note: '청약 물량이 많은 지역이나 비인기 단지부터 노려보는 전략이 현실적입니다.' };
    if (total >= 30) return { label: '지방 중소도시 도전권', cls: 'warn', note: '지방 중소도시나 미달 가능성이 있는 단지에서 기회를 찾아보세요.' };
    return { label: '기반 다지기 단계', cls: 'warn', note: '가점만으로는 어렵습니다. 특별공급 자격을 먼저 점검하는 편이 빠릅니다.' };
  }

  /* ------------------------------------------------------------------ */
  /* 2. 청약 예치금 (별표 2)                                            */
  /* ------------------------------------------------------------------ */
  const DEPOSITS = {
    '85': { label: '85㎡ 이하', seoul_busan: 300, metro: 250, city: 200 },
    '102': { label: '102㎡ 이하', seoul_busan: 600, metro: 400, city: 300 },
    '135': { label: '135㎡ 이하', seoul_busan: 1000, metro: 700, city: 400 },
    all: { label: '모든 면적', seoul_busan: 1500, metro: 1000, city: 500 },
  };
  const REGION_LABEL = { seoul_busan: '서울·부산', metro: '기타 광역시', city: '기타 시·군' };

  function depositTier(area) {
    if (!(area > 0)) return null;
    if (area <= 85) return '85';
    if (area <= 102) return '102';
    if (area <= 135) return '135';
    return 'all';
  }

  /** @returns {{tier:string, amount:number, label:string}|null} 금액 단위 만원 */
  function calcDeposit(region, area) {
    const tier = depositTier(area);
    if (!tier) return null;
    return { tier, amount: DEPOSITS[tier][region], label: DEPOSITS[tier].label };
  }

  /* ------------------------------------------------------------------ */
  /* 3. 취득세 (지방세법 제11조·제13조의2·제151조, 농특세법)              */
  /* ------------------------------------------------------------------ */
  /** 1~3% 기본세율(%). 6억 초과~9억 이하 누진식, 소수 넷째자리까지 */
  function generalRatePct(price) {
    if (price <= 600000000) return 1;
    if (price <= 900000000) {
      const raw = ((price / 100000000) * 2) / 3 - 3; // %
      return Math.round(raw * 10000) / 10000;
    }
    return 3;
  }

  /**
   * @param {{price:number, homes:number, region:'regulated'|'capital'|'local',
   * over85:boolean, firstHome:boolean, temporaryTwo:boolean}} p
   */
  function calcTax(p) {
    const price = p.price;
    const adjusted = p.region === 'regulated';
    let bracket, ratePct, eduPct, agriPct;

    if (p.homes <= 1 || (p.homes === 2 && (!adjusted || p.temporaryTwo))) {
      bracket = 'general';
      ratePct = generalRatePct(price);
      eduPct = ratePct / 10;
      agriPct = 0.2;
    } else if ((p.homes === 2 && adjusted) || (p.homes === 3 && !adjusted)) {
      bracket = 'heavy8';
      ratePct = 8;
      eduPct = 0.4;
      agriPct = 0.6;
    } else {
      bracket = 'heavy12';
      ratePct = 12;
      eduPct = 0.4;
      agriPct = 1.0;
    }

    let base = (price * ratePct) / 100;
    const edu = (price * eduPct) / 100;
    let agri = p.over85 ? (price * agriPct) / 100 : 0;
    let relief = 0;

    if (p.firstHome && price <= 1200000000) {
      relief = Math.min(base, 2000000);
      base -= relief;
      // 생애최초 감면 시 85㎡ 초과 주택은 감면세액의 20%를 농특세로 추가 납부
      if (p.over85) agri += relief * 0.2;
    }

    const total = base + edu + agri;
    return {
      bracket,
      ratePct,
      eduPct,
      agriPct: p.over85 ? agriPct : 0,
      base,
      edu,
      agri,
      relief,
      total,
      effectivePct: price > 0 ? (total / price) * 100 : 0,
    };
  }

  /* ------------------------------------------------------------------ */
  /* 4. 주담대 한도 (LTV + 금액한도 + 스트레스 DSR)                      */
  /* ------------------------------------------------------------------ */
  const STRESS = { regulated: 3.0, capital: 3.0, local: 0.75 };

  function ltvRatio(p) {
    const { region, homes, firstHome, temporaryTwo } = p;
    if (homes <= 1) {
      if (firstHome) return region === 'local' ? 0.8 : 0.7;
      return region === 'regulated' ? 0.4 : 0.7;
    }
    if (homes === 2) {
      if (temporaryTwo) return region === 'regulated' ? 0.4 : 0.7;
      return region === 'local' ? 0.6 : 0;
    }
    return region === 'local' ? 0.6 : 0;
  }

  /** 수도권·규제지역 주택가격 구간별 금액 한도 (원). 지방은 null */
  function amountCap(price, region) {
    if (region === 'local') return null;
    if (price <= 1500000000) return 600000000;
    if (price <= 2500000000) return 400000000;
    return 200000000;
  }

  /** 원리금균등 월 상환액 */
  function pmt(principal, annualRatePct, months) {
    if (principal <= 0 || months <= 0) return 0;
    const r = annualRatePct / 100 / 12;
    if (r === 0) return principal / months;
    return (principal * r) / (1 - Math.pow(1 + r, -months));
  }

  function calcLoan(p) {
    const notes = [];
    const ltv = ltvRatio(p);
    const cap = amountCap(p.price, p.region);

    // 만기 상한: 수도권·규제지역 30년, 지방 40년
    let term = p.term;
    if (p.region !== 'local' && term > 30) {
      term = 30;
      notes.push('수도권·규제지역 은행 주담대 만기는 30년이 상한이라 30년으로 계산했습니다.');
    }

    const byLtv = p.price * ltv;
    let byLtvCapped = byLtv;
    if (p.firstHome && p.region === 'local') byLtvCapped = Math.min(byLtv, 600000000);

    const stress = STRESS[p.region];
    const months = term * 12;
    const capAnnual = Math.max(0, p.income * 0.4 - p.existing);
    const capMonthly = capAnnual / 12;
    const testRate = (p.ratePct + stress) / 100 / 12;
    let byDsr = 0;
    if (capMonthly > 0 && testRate > 0) {
      byDsr = (capMonthly * (1 - Math.pow(1 + testRate, -months))) / testRate;
    }

    const candidates = [{ key: 'ltv', value: byLtvCapped }];
    if (cap !== null) candidates.push({ key: 'cap', value: cap });
    candidates.push({ key: 'dsr', value: byDsr });
    const winner = candidates.reduce((a, b) => (b.value < a.value ? b : a));
    const binding = winner.key;
    const limit = Math.max(0, Math.floor(winner.value / 1000000) * 1000000); // 100만원 단위 절사

    const monthly = pmt(limit, p.ratePct, months);
    const realDsr = p.income > 0 ? ((monthly * 12 + p.existing) / p.income) * 100 : 0;

    if (p.income <= 0) notes.push('연소득이 0으로 입력되어 DSR 한도가 0원입니다. 소득을 입력해 주세요.');
    if (ltv === 0) notes.push('규제지역·수도권에서 기존 집을 처분하지 않는 1주택자·다주택자의 추가 구입은 대출이 사실상 불가합니다.');
    if (limit > 0 && limit + p.existing <= 100000000) notes.push('총대출이 1억원 이하면 DSR 규제 적용 대상이 아닐 수 있습니다.');

    return {
      ltvPct: ltv * 100,
      byLtv: byLtvCapped,
      cap,
      byDsr,
      limit,
      binding,
      term,
      months,
      monthly,
      realDsr,
      stress,
      notes,
    };
  }

  /* ------------------------------------------------------------------ */
  /* UI                                                                 */
  /* ------------------------------------------------------------------ */
  const state = {};

  function readRadio(name, fallback) {
    const el = document.querySelector(`input[name="${name}"]:checked`);
    return el ? el.value : fallback;
  }

  /* --- 1. 가점 --- */
  function updateScore() {
    const input = {
      birth: $('birth').value,
      marriage: $('marriage').value,
      disposal: $('disposal').value,
      base: $('base-date').value,
      dependents: Number($('dependents').value) || 0,
      account: $('account').value,
      spouseAccount: $('spouse-account').value,
      ownsHouse: !$('no-house').checked,
    };
    const r = calcScore(input);
    state.score = r;

    $('score-total').textContent = r.total;
    $('score-homeless').textContent = r.homelessScore;
    $('score-dependents').textContent = r.dependentScore;
    $('score-account').textContent = r.accountTotal;

    // 게이지: 258 길이 기준
    const ratio = clamp(r.total / 84, 0, 1);
    $('gauge-fill').style.strokeDashoffset = String(258 - 258 * ratio);

    // 무주택기간
    if (r.ownsHouse) {
      $('homeless-years').textContent = '주택 보유';
      $('homeless-note').textContent = '1호 이상 보유한 세대는 가점제 1순위 대상이 아니라 무주택기간 점수가 0점입니다.';
    } else if (r.isMinorUnmarried) {
      $('homeless-years').textContent = '만 30세 미만 미혼';
      $('homeless-note').textContent = '만 30세가 되면 그날부터 무주택기간이 기산됩니다.';
    } else if (!r.homelessStart) {
      $('homeless-years').textContent = '생년월일 입력 필요';
      $('homeless-note').textContent = '생년월일을 넣으면 자동으로 계산됩니다.';
    } else {
      const y = r.homelessYears;
      $('homeless-years').textContent = `${y}년`;
      const nextPts = y < 15 ? homelessScore(y + 1) - r.homelessScore : 0;
      $('homeless-note').textContent =
        y >= 15
          ? '15년 이상으로 만점입니다.'
          : `1년 더 채우면 +${nextPts}점 (${homelessScore(y + 1)}점).`;
    }
    $('bar-homeless').style.width = `${(r.homelessScore / 32) * 100}%`;
    $('bar-homeless').className = 'warm';

    // 부양가족
    const depCount = Number($('dependents').value) || 0;
    $('dependents-note').textContent =
      depCount >= 6 ? '6명 이상은 만점(35점)입니다.' : `1명당 5점, ${6 - depCount}명 더 있으면 만점입니다.`;
    $('bar-dependents').style.width = `${(r.dependentScore / 35) * 100}%`;
    $('bar-dependents').className = '';

    // 통장
    const months = r.accountMonths;
    const yy = Math.floor(months / 12);
    const mm = months % 12;
    $('account-years').textContent = months ? `${yy}년 ${mm}개월` : '가입일 입력 필요';
    $('account-note').textContent = r.spouseBonus
      ? `본인 ${r.accountScore}점 + 배우자 통장 ${r.spouseBonus}점 (합계 17점 상한)`
      : '배우자 통장 가입기간의 50%를 최대 3점까지 더할 수 있습니다.';
    $('bar-account').style.width = `${(r.accountTotal / 17) * 100}%`;
    $('bar-account').className = 'cool';

    // 판정
    const band = r.ownsHouse
      ? { label: '가점제 대상 아님', cls: 'muted', note: '주택을 보유한 세대는 가점제 1순위에서 제외되고 추첨제로 청약합니다. 처분해 무주택이 되면 그때부터 무주택기간이 다시 시작됩니다.' }
      : scoreBand(r.total);
    const bandEl = $('score-band');
    bandEl.textContent = band.label;
    bandEl.className = `gauge-caption ${band.cls}`;
    $('score-band-note').textContent = band.note;

    // 조언
    const tips = [];
    if (r.ownsHouse) {
      tips.push('가점으로는 청약이 어렵습니다. 처분 계획이 있다면 처분일을 넣어 점수를 다시 확인해 보세요.');
    }
    if (r.isMinorUnmarried) {
      tips.push('만 30세 전이라면 무주택기간 점수는 아직 0점입니다. 그동안 부양가족·통장 점수를 쌓는 게 유리합니다.');
    } else if (!r.ownsHouse && r.homelessYears < 15) {
      tips.push(`무주택기간은 버티는 만큼 점수가 됩니다. 지금 집을 사면 이 ${r.homelessScore}점이 0점으로 돌아갑니다.`);
    }
    if (depCount < 6) {
      tips.push('부모님을 부양가족으로 올리려면 내가 세대주이고, 공고일 기준 3년 이상 같은 등본에 함께 거주해야 합니다.');
    }
    if (!input.spouseAccount) {
      tips.push('배우자 통장이 있다면 가입일을 넣어 보세요. 최대 3점이 더해집니다.');
    }
    if (r.total < 55) {
      tips.push('가점이 낮다면 신혼부부·생애최초·다자녀 등 특별공급이 더 현실적인 경우가 많습니다.');
    }
    tips.push('청약홈 자격확인에서 1순위 요건(가입 2년 이상·납입 횟수)을 먼저 확인하세요.');
    $('score-advice').innerHTML = tips.slice(0, 4).map((t) => `<li>${t}</li>`).join('');

    // 복사용 텍스트
    state.scoreText =
      `[청약가점] ${r.total}점 / 84점 (${band.label})\n` +
      `· 무주택기간 ${r.ownsHouse ? '주택 보유' : r.homelessYears + '년'} → ${r.homelessScore}점\n` +
      `· 부양가족 ${depCount}명 → ${r.dependentScore}점\n` +
      `· 통장 가입 ${yy}년 ${mm}개월 → ${r.accountTotal}점\n` +
      `기준일 ${$('base-date').value} · 「주택공급에 관한 규칙」 별표 1`;
  }

  /* --- 2. 예치금 --- */
  function updateDeposit() {
    const region = readRadio('region', 'seoul_busan');
    const area = Number($('area').value);
    const balance = Number($('balance').value) || 0;
    const r = calcDeposit(region, area);
    const rowEls = document.querySelectorAll('#deposit-table-body tr');

    if (!r) {
      $('deposit-amount').textContent = '-';
      $('deposit-sub').textContent = '전용면적을 입력해 주세요.';
      rowEls.forEach((tr) => tr.classList.remove('is-active'));
      return;
    }
    $('deposit-amount').textContent = nf.format(r.amount);
    $('deposit-sub').textContent = `${REGION_LABEL[region]} · 전용 ${r.label} · ${nf.format(area)}㎡`;

    rowEls.forEach((tr) => {
      const on = tr.dataset.tier === r.tier;
      tr.classList.toggle('is-active', on);
      const cells = tr.querySelectorAll('td');
      cells.forEach((td, i) => {
        const key = ['seoul_busan', 'metro', 'city'][i];
        td.style.fontWeight = on && key === region ? '900' : '';
      });
    });

    const need = r.amount - balance;
    $('balance-now').textContent = `${nf.format(balance)}만원`;
    const needEl = $('balance-need');
    if (need > 0) {
      needEl.textContent = `${nf.format(need)}만원`;
      needEl.className = 'need';
    } else {
      needEl.textContent = `충족 (+${nf.format(-need)}만원)`;
      needEl.className = 'ok';
    }
    $('balance-bar').style.setProperty('--w', `${clamp((balance / r.amount) * 100, 0, 100)}%`);
    $('balance-bar').style.width = `${clamp((balance / r.amount) * 100, 0, 100)}%`;
    document.querySelector('.balance-box').classList.toggle('done', need <= 0);
    $('balance-bar').classList.toggle('warm', need > 0);

    state.depositText = `[청약 예치금] ${REGION_LABEL[region]} · 전용 ${nf.format(area)}㎡ → ${nf.format(r.amount)}만원 필요 (현재 ${nf.format(balance)}만원)`;
  }

  /* --- 3. 취득세·대출 --- */
  function updateTax() {
    const price = Math.max(0, Number($('price').value) || 0) * 10000; // 만원 → 원
    const region = $('region-type').value;
    const homes = Number(readRadio('homes', '1'));
    const over85 = readRadio('area85', '0') === '1';
    const firstHome = $('first-home').checked;
    const temporaryTwo = $('temp-2').checked;

    $('price-korean').textContent = wonToKorean(price);
    $('temp-2-wrap').hidden = homes !== 2;
    if (homes !== 2) $('temp-2').checked = false;

    const tax = calcTax({ price, homes, region, over85, firstHome, temporaryTwo });
    state.tax = tax;

    $('tax-total').textContent = won(tax.total);
    const bracketLabel = tax.bracket === 'general' ? '일반세율' : tax.bracket === 'heavy8' ? '중과 8%' : '중과 12%';
    $('tax-sub').textContent = `${bracketLabel} · 실효 부담률 ${tax.effectivePct.toFixed(2)}%`;
    $('tax-base').textContent = `${won(tax.base)}원`;
    $('tax-edu').textContent = `${won(tax.edu)}원`;
    $('tax-agri').textContent = over85 ? `${won(tax.agri)}원` : '해당 없음 (85㎡ 이하)';
    if (tax.relief > 0) {
      $('tax-first-row').hidden = false;
      $('tax-first').textContent = `-${won(tax.relief)}원`;
    } else {
      $('tax-first-row').hidden = true;
    }
    $('tax-rate-note').textContent =
      `취득세율 ${tax.ratePct.toFixed(tax.bracket === 'general' ? 4 : 0)}% + 지방교육세 ${tax.eduPct.toFixed(4)}%` +
      (over85 ? ` + 농특세 ${tax.agriPct}%` : '') +
      (tax.relief
        ? ' · 생애최초 감면 반영 (12억원 이하, 3개월 내 전입·3년 이상 거주 요건 충족 시)'
        : '');

    const income = Math.max(0, Number($('income').value) || 0) * 10000;
    const existing = Math.max(0, Number($('existing').value) || 0) * 10000;
    const ratePct = Number($('rate').value);
    const term = Number($('term').value);

    const loan = calcLoan({ price, region, homes, firstHome, temporaryTwo, income, existing, ratePct, term });
    state.loan = loan;

    $('loan-amount').textContent = toMan(loan.limit);
    const bindLabel = loan.binding === 'dsr' ? 'DSR' : loan.binding === 'cap' ? '금액 한도' : 'LTV';
    $('loan-sub').textContent = `${bindLabel}가 한도를 결정 · ${loan.term}년 만기 기준`;

    $('ltv-pct').textContent = `${loan.ltvPct}%`;
    $('limit-ltv').textContent = `${toMan(loan.byLtv)}만원`;
    $('limit-cap').textContent = loan.cap === null ? '제한 없음' : `${toMan(loan.cap)}만원`;
    $('limit-dsr').textContent = `${toMan(loan.byDsr)}만원`;
    $('dsr-note').textContent = `스트레스 +${loan.stress}%p`;

    const scale = Math.max(price, 1);
    $('bar-ltv').style.width = `${clamp((loan.byLtv / scale) * 100, 0, 100)}%`;
    $('bar-cap').style.width = `${loan.cap === null ? 100 : clamp((loan.cap / scale) * 100, 0, 100)}%`;
    $('bar-dsr').style.width = `${clamp((loan.byDsr / scale) * 100, 0, 100)}%`;
    $('bar-dsr').className = loan.binding === 'dsr' ? 'warm' : 'cool';
    $('bar-ltv').className = loan.binding === 'ltv' ? '' : 'cool';

    $('monthly').textContent = `${won(loan.monthly)}원`;
    $('real-dsr').textContent = income > 0 ? `${loan.realDsr.toFixed(1)}%` : '-';
    const cash = price - loan.limit + tax.total;
    $('cash-needed').textContent = wonToKorean(cash);
    $('loan-warn').textContent = loan.notes.join(' ');

    state.taxText =
      `[내집마련 진단] ${wonToKorean(price)} · ${homes}주택 · ${region === 'regulated' ? '규제지역' : region === 'capital' ? '수도권 비규제' : '지방 비규제'}\n` +
      `· 취득세 합계 ${won(tax.total)}원 (취득세 ${won(tax.base)} + 지방교육세 ${won(tax.edu)} + 농특세 ${won(tax.agri)})\n` +
      `· 대출 가능액 ${toMan(loan.limit)}만원 (${bindLabel} 기준), 월 ${won(loan.monthly)}원\n` +
      `· 필요 자기자본 약 ${wonToKorean(cash)}`;
  }

  /* ------------------------------------------------------------------ */
  /* 5. 금융권 금리 시세 (data/rates.json → 실패 시 아래 기본값)         */
  /* ------------------------------------------------------------------ */
  const RATES_VERSION = '20261215';

  // data/rates.json 을 못 불러와도 화면이 비지 않도록 같은 값으로 대체합니다.
  // 이 블록은 scripts/update_rates.py 가 data/rates.json 과 함께 다시 씁니다. 손으로 고치지 마세요.
  const RATES_FALLBACK = {
    updatedAt: '2026-12-15',
    sourceSummary: '금융상품통합비교공시시스템(금융감독원) 금융회사 상품정보 · finlife.fss.or.kr 2026년 11월 공시 · 아파트 담보·분할상환 최저~최고 금리 · 2026-12-15 확인',
    marketRange: { asOf: '2026-12-10', fixedLabel: '5년 고정·주기형', fixedRange: [4.37, 6.36], variableLabel: '6개월 변동', variableRange: [4.51, 6.65], source: '뉴시스·파이낸셜뉴스 2026-12-10 보도(5대 은행 공시 금리)' },
    banks: [
      { id: 'kb', name: 'KB국민은행', short: 'KB국민', fixedRange: [4.79, 5.29], fixedProduct: 'KB스타 아파트담보대출 혼합금리(주택자금) 고정금리', variableRange: [5.24, 6.14], variableProduct: 'KB주택담보대출변동 (일반자금) 변동금리', url: 'https://obank.kbstar.com/quics?page=C016530', urlLabel: 'KB국민은행 대출 안내' },
      { id: 'shinhan', name: '신한은행', short: '신한', fixedRange: [4.48, 5.88], fixedProduct: '신한주택대출(아파트) 고정금리', variableRange: [4.45, 5.85], variableProduct: '신한주택대출(아파트) 변동금리', url: 'https://www.shinhan.com/hpe/index.jsp', urlLabel: '신한은행 홈페이지' },
      { id: 'hana', name: '하나은행', short: '하나', fixedRange: [4.8, 6.0], fixedProduct: '하나원큐아파트론2 고정금리', variableRange: [4.77, 5.97], variableProduct: '하나원큐아파트론2 변동금리', url: 'https://www.kebhana.com/', urlLabel: '하나은행 홈페이지' },
      { id: 'woori', name: '우리은행', short: '우리', fixedRange: [4.96, 6.16], fixedProduct: '우리아파트론 고정금리', variableRange: [4.32, 5.52], variableProduct: '우리아파트론 변동금리', url: 'https://spot.wooribank.com/pot/Dream?withyou=CQPNC0013', urlLabel: '우리은행 주택담보대출 안내' },
      { id: 'nh', name: 'NH농협은행', short: 'NH농협', fixedRange: [4.56, 6.36], fixedProduct: 'NH주택담보대출 고정금리', variableRange: [4.48, 6.48], variableProduct: 'NH주택담보대출 변동금리', url: 'https://banking.nonghyup.com/nhbank.html', urlLabel: 'NH농협은행 인터넷뱅킹' },
    ],
    policyRates: [
      { id: 'didimdol', name: '내집마련 디딤돌대출', org: '주택도시기금', rateRange: [2.85, 4.15], rateLabel: '부부합산 소득·만기별 연 2.85~4.15%', applyRate: 3.8, applyLabel: '30년·소득 4천~7천만원 구간 3.80%', fixed: false, summary: '무주택 세대주 · 부부합산 연소득 6천만원 이하(생애최초 7천만원·신혼 8.5천만원) · 5억원 이하 85㎡ 이하 주택', limitLabel: '최대 2억원 (생애최초 2.4억·신혼 3.2억)', note: '지방 소재 주택은 0.2%p 차감, 순수 고정금리는 0.3%p 가산, 우대금리 최대 0.5%p', asOf: '2026년 11월 기준(12월 동결)', url: 'https://nhuf.molit.go.kr/', urlLabel: '주택도시기금 포털' },
      { id: 'bogeumjari', name: '보금자리론', org: '한국주택금융공사', rateRange: [5.0, 5.4], rateLabel: '만기 10~50년 연 5.00~5.40% (아낌e 5.00~5.30%)', applyRate: 5.2, applyLabel: '아낌e 30년 5.20%', fixed: true, summary: '부부 기준 무주택 또는 1주택(3년 내 처분) · 6억원 이하 주택 · 연소득 7천만원 이하', limitLabel: '최대 3.6억원 (생애최초 4.2억·다자녀 4억)', note: '실행일부터 만기까지 고정금리, 우대금리 최대 1.0%p(적용 시 최저 4.00%), 규제지역 +0.2%p', asOf: '2026-11-09 공시(12월 동일)', url: 'https://bank.hf.go.kr/IBMN01M002', urlLabel: '한국주택금융공사 보금자리론' },
    ],
    notes: [
      '표의 금리는 은행이 공시한 아파트 담보·분할상환 상품의 최저~최고 금리입니다.',
      '표시 금리는 은행이 공시한 최저~최고 범위입니다. 실제 내 금리는 신용점수·담보·소득·우대 조건에 따라 이 범위 안에서 정해집니다.',
      '2026년 12월 현재 5년 고정(주기·혼합형) 금리가 6개월 변동보다 낮은 구간이 많습니다. 단기 금리(코픽스·은행채 6개월)가 오르고 장기 금리(은행채 5년)는 내린 영향입니다.',
      '금리는 수시로 바뀝니다. 실행 전에 은행 앱의 개인별 금리 조회나 상담으로 확인하세요.',
    ],
  };

  const fmtRate = (n) => Number(n).toFixed(2);
  const fmtRange = (r) => `${fmtRate(r[0])}~${fmtRate(r[1])}%`;
  /** 범위의 중간값 (소수 둘째자리) */
  const rateMid = (r) => Math.round(((Number(r[0]) + Number(r[1])) / 2) * 100) / 100;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])
    );
  }

  function loadRates() {
    const url = `data/rates.json?v=${RATES_VERSION}`;
    if (typeof fetch !== 'function') return Promise.resolve(RATES_FALLBACK);
    return fetch(url, { cache: 'no-cache' })
      .then((res) => {
        if (!res.ok) throw new Error(`rates.json ${res.status}`);
        return res.json();
      })
      .then((data) => (data && Array.isArray(data.banks) && data.banks.length ? data : RATES_FALLBACK))
      .catch(() => RATES_FALLBACK);
  }

  function renderRates(data) {
    state.rates = data;
    const upd = $('rates-updated');
    if (upd) upd.textContent = data.updatedAt || '-';
    const src = $('rates-source');
    if (src) src.textContent = data.sourceSummary || '';

    const mr = data.marketRange || {};
    if ($('stat-fixed') && mr.fixedRange) $('stat-fixed').textContent = fmtRange(mr.fixedRange);
    if ($('stat-variable') && mr.variableRange) $('stat-variable').textContent = fmtRange(mr.variableRange);
    if ($('stat-policy') && data.policyRates && data.policyRates.length) {
      const minPolicy = Math.min.apply(null, data.policyRates.map((p) => Number(p.rateRange[0])));
      $('stat-policy').textContent = `${fmtRate(minPolicy)}%`;
    }
    if (mr.asOf && $('stat-fixed')) {
      const li = $('stat-fixed').parentNode;
      if (li) li.title = `${mr.asOf} 기준 · ${mr.source || ''}`;
    }

    const body = $('rate-bank-body');
    if (body) {
      body.innerHTML = (data.banks || [])
        .map((b) => {
          const bank = esc(b.short || b.name);
          return `
          <tr>
            <th scope="row" data-label="은행"><span class="rate-bank">${bank}</span><span class="rate-full">${esc(b.name)}</span></th>
            <td data-label="5년 고정·주기형">
              <span class="rate-line"><span class="rate-val">${fmtRange(b.fixedRange)}</span><button type="button" class="rate-apply" data-rate="${rateMid(b.fixedRange)}" data-kind="5년 고정" data-bank="${bank}">적용</button></span>
              <small class="rate-prod">${esc(b.fixedProduct)}</small>
            </td>
            <td data-label="6개월 변동">
              <span class="rate-line"><span class="rate-val">${fmtRange(b.variableRange)}</span><button type="button" class="rate-apply" data-rate="${rateMid(b.variableRange)}" data-kind="6개월 변동" data-bank="${bank}">적용</button></span>
              <small class="rate-prod">${esc(b.variableProduct)}</small>
            </td>
            <td data-label="공식 상품"><a class="rate-link" href="${esc(b.url)}" target="_blank" rel="noopener noreferrer">공식 상품 보기 ↗</a></td>
          </tr>`;
        })
        .join('');
    }

    const grid = $('policy-grid');
    if (grid) {
      grid.innerHTML = (data.policyRates || [])
        .map((p) => {
          const typeLabel = p.fixed ? '만기까지 고정' : '소득·만기별 차등';
          return `
          <article class="policy-card">
            <div class="policy-head">
              <h3>${esc(p.name)}</h3>
              <span class="policy-org">${esc(p.org)}</span>
            </div>
            <p class="policy-rate">연 ${fmtRange(p.rateRange)}<span class="policy-type">${typeLabel}</span></p>
            <p class="policy-rate-label">${esc(p.rateLabel)}</p>
            <ul class="policy-meta">
              <li><b>대상</b>${esc(p.summary)}</li>
              <li><b>한도</b>${esc(p.limitLabel)}</li>
              <li><b>참고</b>${esc(p.note)}</li>
            </ul>
            <div class="policy-actions">
              <button type="button" class="btn btn-primary btn-sm rate-apply" data-rate="${p.applyRate}" data-kind="${esc(p.name)}" data-bank="">이 금리로 계산기 적용</button>
              <a class="policy-link" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.urlLabel)} ↗</a>
            </div>
            <p class="policy-asof">기준 ${esc(p.asOf)} · 적용 버튼은 ${esc(p.applyLabel)}</p>
          </article>`;
        })
        .join('');
    }

    const notes = $('rates-notes');
    if (notes) {
      const list = (data.notes || []).slice();
      if (mr.asOf) list.unshift(`${mr.asOf} 기준 5대 은행 신규 취급 금리는 5년 고정 ${fmtRange(mr.fixedRange)}, 6개월 변동 ${fmtRange(mr.variableRange)}였습니다(${mr.source}).`);
      notes.innerHTML = list.map((n) => `<li>${esc(n)}</li>`).join('');
    }
  }

  function applyRateToCalc(rate, kind, bank) {
    const el = $('rate');
    if (!el || !isFinite(rate)) return;
    const step = Number(el.step) || 0.05;
    const snapped = Math.round(Math.round(clamp(rate, Number(el.min), Number(el.max)) / step) * step * 100) / 100;
    el.value = String(snapped);
    const applied = Number(el.value) || snapped;
    const out = $('rate-out');
    if (out) out.textContent = `${applied.toFixed(2)}%`;
    updateTax();

    const note = $('rate-apply-note');
    if (note) {
      note.textContent = `${bank ? bank + ' ' : ''}${kind} 금리 ${applied.toFixed(2)}%를 계산기에 넣었습니다.`;
      note.classList.add('is-fresh');
      window.setTimeout(() => note.classList.remove('is-fresh'), 3000);
    }

    const box = document.querySelector('#tax .loan-inputs');
    if (box) {
      box.open = true;
      box.classList.add('is-applied');
      window.setTimeout(() => box.classList.remove('is-applied'), 2400);
    }
    const target = $('tax');
    if (target && target.scrollIntoView) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function initRates() {
    loadRates().then(renderRates);
    document.addEventListener('click', (e) => {
      const btn = e.target && e.target.closest ? e.target.closest('.rate-apply') : null;
      if (!btn) return;
      applyRateToCalc(Number(btn.dataset.rate), btn.dataset.kind || '금리', btn.dataset.bank || '');
    });
  }

  /* --- 공통 --- */
  function copyText(text, noteEl) {
    const done = () => {
      noteEl.textContent = '결과를 복사했습니다. 붙여넣기 해 보세요.';
      setTimeout(() => (noteEl.textContent = ''), 3000);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
    } else {
      fallbackCopy(text, done);
    }
  }

  function fallbackCopy(text, done) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
      done();
    } catch (e) {
      /* noop */
    }
    document.body.removeChild(ta);
  }

  function initChecklist() {
    const KEY = 'cheongyak-checklist-v1';
    let saved = {};
    try {
      saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {};
    } catch (e) {
      saved = {};
    }
    const boxes = Array.from(document.querySelectorAll('#checklist-body input[type=checkbox]'));
    boxes.forEach((box) => {
      if (saved[box.dataset.key]) box.checked = true;
      box.addEventListener('change', () => {
        saved[box.dataset.key] = box.checked;
        try {
          localStorage.setItem(KEY, JSON.stringify(saved));
        } catch (e) {
          /* 저장 실패는 무시 */
        }
        renderProgress();
      });
    });
    function renderProgress() {
      const done = boxes.filter((b) => b.checked).length;
      $('check-count').textContent = `${done} / ${boxes.length}`;
      $('check-bar').style.width = `${(done / boxes.length) * 100}%`;
    }
    state.renderProgress = renderProgress;
    renderProgress();
  }

  function bindChips(selector, inputId, after) {
    document.querySelectorAll(selector).forEach((chip) => {
      chip.addEventListener('click', () => {
        const attr = chip.dataset.area || chip.dataset.price;
        $(inputId).value = attr;
        document.querySelectorAll(selector).forEach((c) => c.classList.toggle('is-on', c === chip));
        after();
      });
    });
  }

  function init() {
    // 오늘 날짜 기본값
    const today = new Date();
    const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    $('base-date').value = iso(today);
    $('birth').max = iso(today);
    $('marriage').max = iso(today);
    $('disposal').max = iso(today);
    $('account').max = iso(today);
    $('spouse-account').max = iso(today);

    // 가점
    ['birth', 'marriage', 'disposal', 'base-date', 'account', 'spouse-account'].forEach((id) =>
      $(id).addEventListener('input', updateScore)
    );
    $('no-house').addEventListener('change', updateScore);
    $('dependents').addEventListener('input', () => {      const v = clamp(Number($('dependents').value) || 0, 0, 6);
      $('dependents').value = v;
      updateScore();
    });
    document.querySelectorAll('.step-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const cur = Number($('dependents').value) || 0;
        $('dependents').value = clamp(cur + Number(btn.dataset.step), 0, 6);
        updateScore();
      });
    });
    $('score-copy').addEventListener('click', () => copyText(state.scoreText || '', $('score-copy-note')));

    $('score-form').addEventListener('reset', () => {
      setTimeout(() => {
        $('birth').value = '1987-04-18';
        $('account').value = '2013-09-02';
        $('dependents').value = '3';
        $('no-house').checked = true;
        $('base-date').value = iso(today);
        updateScore();
      }, 0);
    });

    // 예치금
    document.querySelectorAll('input[name=region], #area, #balance').forEach((el) =>
      el.addEventListener('input', updateDeposit)
    );
    bindChips('#deposit .chip', 'area', updateDeposit);
    $('area').addEventListener('input', () => {
      document.querySelectorAll('#deposit .chip').forEach((c) => c.classList.toggle('is-on', Number(c.dataset.area) === Number($('area').value)));
    });
    $('deposit-form').addEventListener('reset', () => {
      setTimeout(() => {
        $('area').value = '84';
        $('balance').value = '850';
        document.querySelectorAll('#deposit .chip').forEach((c) => c.classList.toggle('is-on', c.dataset.area === '84'));
        updateDeposit();
      }, 0);
    });

    // 취득세·대출
    ['price', 'income', 'existing'].forEach((id) => $(id).addEventListener('input', updateTax));
    ['region-type', 'term'].forEach((id) => $(id).addEventListener('change', updateTax));
    ['first-home', 'temp-2'].forEach((id) => $(id).addEventListener('change', updateTax));
    document.querySelectorAll('input[name=homes], input[name=area85]').forEach((el) =>
      el.addEventListener('change', updateTax)
    );
    $('rate').addEventListener('input', () => {
      $('rate-out').textContent = `${Number($('rate').value).toFixed(2)}%`;
      updateTax();
    });
    bindChips('#tax .chip', 'price', updateTax);
    $('price').addEventListener('input', () => {
      document.querySelectorAll('#tax .chip').forEach((c) => c.classList.toggle('is-on', Number(c.dataset.price) === Number($('price').value)));
    });
    $('tax-form').addEventListener('reset', () => {
      setTimeout(() => {
        $('price').value = '80000';
        $('income').value = '7000';
        $('existing').value = '0';
        $('rate').value = '4.9';
        $('rate-out').textContent = '4.90%';
        $('term').value = '30';
        document.querySelectorAll('#tax .chip').forEach((c) => c.classList.toggle('is-on', c.dataset.price === '80000'));
        updateTax();
      }, 0);
    });
    $('tax-copy').addEventListener('click', () => copyText(state.taxText || '', $('tax-copy-note')));

    initChecklist();
    initRates();
    updateScore();
    updateDeposit();
    updateTax();
  }

  /* 테스트/검증용 노출 */
  window.__DIAG = {
    parseDate, fullYears, fullMonths, homelessScore, dependentScore, accountScore,
    calcScore, scoreBand, depositTier, calcDeposit, generalRatePct, calcTax,
    ltvRatio, amountCap, pmt, calcLoan, DEPOSITS, STRESS,
    loadRates, renderRates, rateMid, fmtRange, applyRateToCalc, RATES_FALLBACK,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
