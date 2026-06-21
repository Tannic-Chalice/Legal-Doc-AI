/**
 * modules.js — LexAI New Modules Frontend Logic
 * Handles: Tab switching, Notice Triage, Contract Risk, Precedent Radar
 */

/* ════════════════════════════════════════
   TAB SWITCHING
════════════════════════════════════════ */
(function initTabs() {
  const tabBtns   = document.querySelectorAll('.tab-btn');
  const tabPanels = document.querySelectorAll('.tab-panel');

  tabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.tab;
      tabBtns.forEach(b => b.classList.toggle('active', b.dataset.tab === target));
      tabPanels.forEach(p => p.classList.toggle('active', p.id === target + '-tab'));
    });
  });

  // Nav links
  document.querySelectorAll('[data-tab]').forEach(el => {
    if (el.tagName === 'A') {
      el.addEventListener('click', (e) => {
        e.preventDefault();
        const target = el.dataset.tab;
        tabBtns.forEach(b => b.classList.toggle('active', b.dataset.tab === target));
        tabPanels.forEach(p => p.classList.toggle('active', p.id === target + '-tab'));
        document.querySelector('.tab-bar').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    }
  });
})();

/* ════════════════════════════════════════
   SAMPLE DOCUMENTS — all modules
════════════════════════════════════════ */
const TRIAGE_SAMPLES = {
  cheque: `LEGAL NOTICE UNDER SECTION 138 OF THE NEGOTIABLE INSTRUMENTS ACT, 1881

To,
Shri Ramesh Kumar,
123, MG Road, Bengaluru - 560001.

Sir/Madam,

Under instructions from and on behalf of my client, M/s. Sharma Enterprises, I hereby serve you with the following legal notice:

That my client had presented a cheque bearing No. 004521 dated 15.03.2024 drawn on HDFC Bank, Koramangala Branch, for a sum of Rs. 3,50,000/- (Rupees Three Lakhs Fifty Thousand Only) in discharge of your legal liability. The said cheque was presented for encashment and was returned unpaid with the remark "Insufficient Funds."

You are hereby called upon to make payment of the aforesaid sum of Rs. 3,50,000/- along with interest at 18% per annum within 15 days of receipt of this notice.

Failing which, my client shall be constrained to file a criminal complaint against you under Section 138 of the NI Act, in which event you shall be liable to imprisonment up to 2 years or fine up to twice the cheque amount, or both.`,

  eviction: `NOTICE OF TERMINATION OF TENANCY AND DEMAND FOR VACANT POSSESSION

To,
Mr. Ajay Verma & Family,
Flat No. 4B, Prestige Apartments, JP Nagar, Bengaluru - 560078.

TAKE NOTICE that you are hereby required to quit, vacate and deliver peaceful possession of the above-mentioned premises on or before 31st May 2024.

Grounds for eviction:
1. Non-payment of rent for the past 6 months totalling Rs. 1,80,000/-
2. Sub-letting without prior written consent of the owner
3. Causing damage to the structural integrity of the premises

In the event of your failure to vacate the premises by the said date, the Owner shall be constrained to initiate legal proceedings under the Karnataka Rent Control Act for your eviction and recovery of arrears, damages and costs. A warrant of possession may be issued against you by the competent court.`,

  tax: `INCOME TAX DEPARTMENT — NOTICE UNDER SECTION 148 OF THE INCOME TAX ACT, 1961

To: Mr. Pradeep Sharma (PAN: ABCPS1234D)

WHEREAS I have reasons to believe that your income chargeable to tax for the Assessment Year 2021-22 has escaped assessment within the meaning of Section 147 of the Income Tax Act, 1961.

You are hereby required to furnish a return of your income for the said assessment year within 30 days of receipt of this notice. The escaped income is estimated at Rs. 12,40,000/-.

Failure to respond may result in best judgment assessment under Section 144 and attachment of your bank accounts and properties. A penalty of 200% of the tax payable may also be imposed under Section 271(1)(c).

Please treat this as URGENT.`
};

const CONTRACT_SAMPLES = {
  nda: `NON-DISCLOSURE AGREEMENT

1. CONFIDENTIALITY OBLIGATIONS
The Recipient shall keep strictly confidential all information disclosed by the Discloser and shall not disclose such information to any third party at any time, in perpetuity, without prior written consent of the Discloser.

2. INTELLECTUAL PROPERTY ASSIGNMENT
Any and all intellectual property, inventions, improvements, works of authorship, or developments conceived, created, or reduced to practice by the Recipient during or after the term of this Agreement that relate in any way to the Discloser's business shall irrevocably vest in and be assigned to the Discloser, without additional compensation.

3. NON-COMPETE
The Recipient hereby agrees that for a period of 5 years from the date of this Agreement, it shall not, directly or indirectly, engage in any business that competes with the Discloser anywhere in India without prior written approval.

4. INDEMNIFICATION
The Recipient shall indemnify, defend and hold harmless the Discloser from any and all claims, losses, damages, penalties or expenses arising out of or related to any breach of this Agreement. This indemnification obligation shall survive termination of this Agreement indefinitely.

5. GOVERNING LAW
This Agreement shall be governed by the laws of England and Wales, and any disputes shall be submitted to the exclusive jurisdiction of the courts of London.`,

  employment: `EMPLOYMENT AGREEMENT

1. EMPLOYMENT AT WILL
Notwithstanding any other provision of this Agreement, the Company may terminate your employment at any time, for any reason or no reason, with or without notice, without cause or justification.

2. INTELLECTUAL PROPERTY
You hereby assign to the Company, without additional compensation, all right, title, and interest in all inventions, discoveries, ideas, and works of authorship that you conceive, make, or reduce to practice during your employment, whether or not using company resources.

3. NON-SOLICITATION AND NON-COMPETE
You agree that for a period of 3 years following termination of employment, you shall not: (a) solicit any employee or contractor of the Company; (b) engage in any work substantially similar to your work at the Company anywhere in India.

4. LIQUIDATED DAMAGES
In the event of breach of clauses 2 or 3, you shall pay to the Company liquidated damages of Rs. 50,00,000 (Fifty Lakhs) as a genuine pre-estimate of loss, which the parties agree is reasonable.

5. SALARY CLAWBACK
If you resign within 24 months of joining, all signing bonuses and relocation allowances shall be repaid to the Company within 30 days, plus interest at 24% per annum.`,

  saas: `SAAS SUBSCRIPTION AGREEMENT

1. AUTOMATIC RENEWAL
This Agreement shall automatically renew for successive one-year terms unless either party provides written notice of non-renewal at least 90 days before the end of the then-current term. Price increases of up to 30% per renewal term may be applied at the Company's sole and absolute discretion without further notice.

2. LIMITATION OF LIABILITY
THE TOTAL LIABILITY OF THE COMPANY SHALL NOT EXCEED THE AMOUNTS PAID IN THE PRECEDING 30 DAYS. IN NO EVENT SHALL THE COMPANY BE LIABLE FOR CONSEQUENTIAL, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR PUNITIVE DAMAGES, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGES.

3. TERMINATION FOR CONVENIENCE
The Company may terminate this Agreement at any time upon 30 days' notice. Customer data will be deleted within 24 hours of termination. No refunds will be provided for prepaid periods.

4. DATA USAGE
Customer grants Company an irrevocable, perpetual, royalty-free license to use, modify, and sublicense all data uploaded to the platform for product improvement and training purposes.`
};

const RADAR_SAMPLES = {
  bail: `The petitioner humbly submits that bail is the rule and jail is the exception as held by this Hon'ble Court in numerous judgments. The accused has been in custody for over 3 months without framing of charges. The fundamental right to personal liberty guaranteed under Article 21 of the Constitution cannot be curtailed arbitrarily. The allegations, though serious, are based solely on the testimony of interested witnesses. The petitioner has deep roots in the community, holds a stable employment, and there is no apprehension of tampering with evidence or absconding. The chargesheet has already been filed and the investigation is complete.`,

  writ: `The petitioner challenges the notification dated 15.03.2024 issued by the State Government under Section 4 of the Land Acquisition Act on the ground that it violates Articles 14, 19 and 21 of the Constitution of India. The acquisition is not for any public purpose and is in fact meant to benefit a private developer. No opportunity of hearing was provided to the petitioner before issuance of the notification. The procedure established by law was not followed. The right to property, though no longer a fundamental right, still attracts protection under Article 300A. The action is arbitrary and violates the basic structure doctrine established in Kesavananda Bharati.`,

  contract_dispute: `The plaintiff seeks specific performance of the agreement to sell dated 12.01.2023 under Section 10 of the Specific Relief Act. The defendant received full consideration and yet refuses to execute the sale deed. The doctrine of frustration under Section 56 of the Indian Contract Act does not apply as no supervening impossibility has occurred. The plaintiff has always been ready and willing to perform his obligations. Penalty clause in clause 8 must be construed under Section 74 of the ICA as reasonable compensation and not as an unenforceable penalty. Time was of the essence as expressly stated in the agreement.`
};

// Populate sample buttons
document.querySelectorAll('.btn-sample[data-triage]').forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.triage;
    if (TRIAGE_SAMPLES[key]) {
      document.getElementById('triageInput').value = TRIAGE_SAMPLES[key];
      document.getElementById('triageInput').dispatchEvent(new Event('input'));
      showToast?.(`Sample "${btn.textContent}" loaded`, 'success');
    }
  });
});

document.querySelectorAll('.btn-sample[data-contract]').forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.contract;
    if (CONTRACT_SAMPLES[key]) {
      document.getElementById('contractInput').value = CONTRACT_SAMPLES[key];
      document.getElementById('contractInput').dispatchEvent(new Event('input'));
      showToast?.(`Sample "${btn.textContent}" loaded`, 'success');
    }
  });
});

document.querySelectorAll('.btn-sample[data-radar]').forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.radar;
    if (RADAR_SAMPLES[key]) {
      document.getElementById('radarInput').value = RADAR_SAMPLES[key];
      document.getElementById('radarInput').dispatchEvent(new Event('input'));
      showToast?.(`Sample "${btn.textContent}" loaded`, 'success');
    }
  });
});

/* ════════════════════════════════════════
   CHAR COUNTERS + ENABLE BUTTONS
════════════════════════════════════════ */
function wireCharCounter(inputId, countId, btnId) {
  const inp = document.getElementById(inputId);
  const cnt = document.getElementById(countId);
  const btn = document.getElementById(btnId);
  if (!inp) return;
  inp.addEventListener('input', () => {
    const l = inp.value.length;
    cnt.textContent = `${l.toLocaleString()} chars`;
    btn.disabled = l < 10;
  });
}
wireCharCounter('triageInput',   'triageCharCount',   'triageBtn');
wireCharCounter('contractInput', 'contractCharCount', 'contractBtn');
wireCharCounter('radarInput',    'radarCharCount',    'radarBtn');

/* ════════════════════════════════════════
   HELPERS
════════════════════════════════════════ */
function esc(str) {
  return String(str)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function setLoader(loaderId, show) {
  const el = document.getElementById(loaderId);
  if (el) el.classList.toggle('hidden', !show);
}

function postForm(url, text) {
  const fd = new FormData();
  fd.append('text', text);
  return fetch(url, { method: 'POST', body: fd }).then(r => r.json());
}

/* ════════════════════════════════════════
   NOTICE TRIAGE
════════════════════════════════════════ */
document.getElementById('triageBtn')?.addEventListener('click', async () => {
  const text = document.getElementById('triageInput').value.trim();
  if (!text) return;

  const resultSec = document.getElementById('triageResult');
  const loader    = document.getElementById('triageLoader');
  const cards     = document.getElementById('triageCards');

  resultSec.classList.remove('hidden');
  loader.classList.remove('hidden');
  cards.classList.add('hidden');
  document.getElementById('triageBtn').disabled = true;

  try {
    const data = await postForm('/triage', text);
    loader.classList.add('hidden');

    if (data.error) { showToast?.(data.error, 'error'); return; }
    const r = data.result;

    // Severity banner
    const banner = document.getElementById('severityBanner');
    const tier   = r.severity_tier || 'MEDIUM';
    banner.className = 'severity-banner sev-' + tier.toLowerCase();
    document.getElementById('sevScore').textContent   = r.severity_score + '/10';
    document.getElementById('sevLabel').textContent   = tier;
    document.getElementById('sevDemand').textContent  = r.demand || '—';
    document.getElementById('sevDeadline').textContent = r.deadline || 'No explicit deadline found';

    // Plain summary
    document.getElementById('plainSummary').textContent = r.plain_summary || '';

    // Red flags
    const rfEl = document.getElementById('redFlags');
    rfEl.innerHTML = (r.red_flags || []).map(f =>
      `<div class="red-flag">${esc(f)}</div>`
    ).join('');

    // Action items
    const aiEl = document.getElementById('actionItems');
    aiEl.innerHTML = (r.action_items || []).map(a =>
      `<li>${esc(a)}</li>`
    ).join('');

    // Entities
    const entEl = document.getElementById('entitiesGrid');
    const ents  = r.entities || {};
    const groups = [
      { label: '💰 Amounts',   items: ents.amounts  || [] },
      { label: '⚖ Sections', items: ents.sections || [] },
      { label: '👤 Persons',   items: ents.persons  || [] },
      { label: '🏢 Orgs',      items: ents.orgs     || [] },
    ];
    entEl.innerHTML = groups.filter(g => g.items.length > 0).map(g => `
      <div class="entity-group">
        <div class="entity-label">${g.label}</div>
        <div class="entity-chips">${g.items.map(i => `<span class="entity-chip">${esc(i)}</span>`).join('')}</div>
      </div>
    `).join('') || '<p style="color:var(--text-3);font-size:0.85rem">No entities extracted.</p>';

    cards.classList.remove('hidden');
    resultSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    showToast?.('Notice analysed!', 'success');

  } catch (e) {
    loader.classList.add('hidden');
    showToast?.('Network error. Please try again.', 'error');
  } finally {
    document.getElementById('triageBtn').disabled = false;
  }
});

/* ════════════════════════════════════════
   CONTRACT RISK SCORER
════════════════════════════════════════ */
document.getElementById('contractBtn')?.addEventListener('click', async () => {
  const text = document.getElementById('contractInput').value.trim();
  if (!text) return;

  const resultSec = document.getElementById('contractResult');
  const loader    = document.getElementById('contractLoader');
  const cards     = document.getElementById('contractCards');

  resultSec.classList.remove('hidden');
  loader.classList.remove('hidden');
  cards.classList.add('hidden');
  document.getElementById('contractBtn').disabled = true;

  try {
    const data = await postForm('/contract_risk', text);
    loader.classList.add('hidden');

    if (data.error) { showToast?.(data.error, 'error'); return; }
    const r = data.result;

    // Risk gauge needle
    const score  = r.overall_score || 0;
    const needle = document.getElementById('gaugeNeedle');
    if (needle) {
      const angle = -90 + (score / 100) * 180;
      needle.setAttribute('transform', `rotate(${angle}, 100, 100)`);
    }
    document.getElementById('riskScoreDisplay').textContent = score;
    document.getElementById('riskVerdict').textContent = r.verdict || '—';
    const contractSummary =
    document.getElementById('contractPlainSummary');

if (contractSummary) {
    contractSummary.textContent =
        r.plain_summary || '';
}

    // Stats
    const rs = r.risk_summary || {};
    document.getElementById('riskStats').innerHTML = `
      <div class="risk-stat critical">🔴 ${rs.CRITICAL || 0} Critical</div>
      <div class="risk-stat high">🟠 ${rs.HIGH_RISK || 0} High</div>
      <div class="risk-stat moderate">🟡 ${rs.MODERATE || 0} Moderate</div>
      <div class="risk-stat standard">🟢 ${rs.STANDARD || 0} Standard</div>
    `;

    // Asymmetry flags
    const asymCard = document.getElementById('asymmetryCard');
    const asymList = document.getElementById('asymmetryList');
    const flags    = r.asymmetry_flags || [];
    if (flags.length > 0) {
      asymCard.style.display = 'block';
      asymList.innerHTML = flags.map(f => `
        <div class="asymmetry-item">
          <div class="asym-issue">⚠️ ${esc(f.issue)}</div>
          <div class="asym-excerpt">${esc(f.excerpt)}</div>
        </div>
      `).join('');
    } else {
      asymCard.style.display = 'none';
    }

    // Clause list
    const clauseEl = document.getElementById('clauseList');
    const clauses  = (r.clauses || []).sort((a, b) => b.risk_score - a.risk_score);
    clauseEl.innerHTML = clauses.map((c, i) => `
      <div class="clause-item">
        <div class="clause-header" onclick="toggleClause(${i})">
          <span class="clause-tier tier-${c.risk_tier}">${c.risk_tier.replace('_', ' ')}</span>
          <span class="clause-heading">${esc(c.heading)}</span>
          <span class="clause-score">${Math.round(c.risk_score * 100)}%</span>
        </div>
        <div class="clause-body" id="clause-body-${i}">
          <p class="clause-text">${esc(c.text.slice(0, 300))}${c.text.length > 300 ? '…' : ''}</p>
          ${c.matched_terms.length > 0 ? `
            <div class="clause-terms">
              ${c.matched_terms.map(t => `<span class="clause-term">${esc(t)}</span>`).join('')}
            </div>` : ''}
        </div>
      </div>
    `).join('') || '<p style="color:var(--text-3)">No clauses found.</p>';

    cards.classList.remove('hidden');
    resultSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    showToast?.('Contract analysed!', 'success');

  } catch (e) {
    loader.classList.add('hidden');
    showToast?.('Network error. Please try again.', 'error');
  } finally {
    document.getElementById('contractBtn').disabled = false;
  }
});

window.toggleClause = function(i) {
  const body = document.getElementById(`clause-body-${i}`);
  if (body) body.classList.toggle('open');
};

/* ════════════════════════════════════════
   PRECEDENT RADAR
════════════════════════════════════════ */
document.getElementById('radarBtn')?.addEventListener('click', async () => {
  const text = document.getElementById('radarInput').value.trim();
  if (!text) return;

  const resultSec = document.getElementById('radarResult');
  const loader    = document.getElementById('radarLoader');
  const cards     = document.getElementById('radarCards');

  resultSec.classList.remove('hidden');
  loader.classList.remove('hidden');
  cards.classList.add('hidden');
  document.getElementById('radarBtn').disabled = true;

  try {
    const data = await postForm('/precedents', text);
    loader.classList.add('hidden');

    if (data.error) { showToast?.(data.error, 'error'); return; }
    const r = data.result;

    // Strength banner
    document.getElementById('strScore').textContent  = r.strength_score + '%';
    document.getElementById('strSummary').textContent =
    r.summary || '';

const radarSummary =
    document.getElementById('radarPlainSummary');

if (radarSummary) {
    radarSummary.textContent =
        r.plain_summary || '';
}

    // Overruled warnings
    const overSec  = document.getElementById('overruledSection');
    const overList = document.getElementById('overruledList');
    const flags    = r.overruled_flags || [];
    if (flags.length > 0) {
      overSec.style.display = 'block';
      overList.innerHTML = flags.map(f => `
        <div class="overruled-item">
          <div class="overruled-case">🚫 ${esc(f.overruled_case)}</div>
          <div class="overruled-arg">Your argument: "${esc(f.argument_snippet)}…"</div>
          <div class="overruled-by">✅ Replaced by: ${esc(f.replaced_by || 'subsequent judgments')}</div>
        </div>
      `).join('');
    } else {
      overSec.style.display = 'none';
    }

    // Precedent cards
    const precEl = document.getElementById('precedentList');
    const precs  = r.precedents || [];
    precEl.innerHTML = precs.map(p => {
      const relClass = p.relevance >= 70 ? 'rel-high' : p.relevance >= 40 ? 'rel-medium' : 'rel-low';
      return `
        <div class="precedent-item">
          <div class="prec-top">
            <div class="prec-citation">
              ${esc(p.citation)}
              <span class="status-${p.status}">${p.status}</span>
            </div>
            <span class="prec-relevance ${relClass}">${p.relevance}% match</span>
          </div>
          <div class="prec-ratio">${esc(p.ratio)}</div>
          <div class="prec-warning">${p.warning}</div>
          <div class="prec-meta">${(p.tags||[]).slice(0,5).map(t => `<span class="prec-tag">${esc(t)}</span>`).join('')}</div>
        </div>
      `;
    }).join('') || '<p style="color:var(--text-3)">No precedents found.</p>';

    cards.classList.remove('hidden');
    resultSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    showToast?.('Precedents found!', 'success');

  } catch (e) {
    loader.classList.add('hidden');
    showToast?.('Network error. Please try again.', 'error');
  } finally {
    document.getElementById('radarBtn').disabled = false;
  }
});