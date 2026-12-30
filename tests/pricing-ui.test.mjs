import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const html = readFileSync(new URL('../pricing.html', import.meta.url), 'utf8');

function makeButton(dataset, active) {
  return {
    dataset, active, pressed: String(active),
    classList: { toggle(_name, value) { this.owner.active = value; } },
    setAttribute(name, value) { if (name === 'aria-pressed') this.pressed = value; },
    addEventListener(name, listener) { if (name === 'click') this.click = listener; },
  };
}
function button(dataset, active) {
  const result = makeButton(dataset, active);
  result.classList.owner = result;
  return result;
}

test('pricing cards expose only compact capacity labels and one selected price', () => {
  const groups = [...html.matchAll(/<div class="pr3-variants"[^>]*>(.*?)<\/div>/g)];
  assert.equal(groups.length, 3);
  for (const [, group] of groups) {
    const options = [...group.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map(m => m[1]);
    assert.deepEqual(options, ['1×', '5×']);
  }
  assert.equal((html.match(/class="pr3-price"/g) || []).length, 4);
});

test('actual monthly pricing click handlers preserve selected variant and capacity for all six states', () => {
  const catalogue = [
    ['Chill Mode', 8, 25, 1],
    ['Deep Chill', 50, 120, 15],
    ['Peak Chill', 200, 500, 225],
  ];
  const cards = catalogue.map(([title]) => {
    const card = { title, price: {}, note: {}, ratio: {}, action: { href: 'https://chilla.beaverlyai.com' } };
    card.options = [button({ capacityVariant: '1' }, true), button({ capacityVariant: '5' }, false)];
    for (const opt of card.options) opt.closest = () => card;
    card.querySelectorAll = () => card.options;
    card.querySelector = selector => ({
      h2: { textContent: title },
      '[data-capacity-variant].is-active': card.options.find(opt => opt.active),
      '.pr3-price': card.price,
      '.pr3-feature span': card.ratio,
      '.pr3-cta': card.action,
    })[selector];
    return card;
  });
  // The visible comparison table is the site's single pricing source. Feed
  // its actual text into the DOM double while the independent catalogue above
  // continues to check all expected prices and selections.
  const body = html.match(/<table aria-labelledby="compare">[\s\S]*?<tbody>([\s\S]*?)<\/tbody>/)?.[1];
  assert.ok(body);
  const comparisonRows = [...body.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map(([, row]) => ({
    cells: [...row.matchAll(/<(?:th|td)\b[^>]*>([\s\S]*?)<\/(?:th|td)>/g)]
      .map(([, textContent]) => ({ textContent })),
  }));
  assert.equal(comparisonRows.length, 7);
  const document = {
    querySelectorAll(selector) {
      if (selector === '.pr3-compare tbody tr') return comparisonRows;
      if (selector === '.pr3-card') return cards;
      if (selector === '[data-capacity-variant]') return cards.flatMap(card => card.options);
      throw new Error('Unexpected selector: ' + selector);
    },
  };
  const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].find(m => m[1].includes('const packages='));
  assert.ok(script);
  runInNewContext(script[1], { document, URL });
  assert.doesNotMatch(html, /data-period="annual"|data-annual-total=|>Yearly<|>You save</);
  for (let index = 0; index < cards.length; index++) {
    const [, base, high, ratio] = catalogue[index];
    const card = cards[index];
    for (let optionIndex = 0; optionIndex < 2; optionIndex++) {
      const monthly = optionIndex === 0 ? base : high;
      const multiplier = optionIndex === 0 ? 1 : 5;
      card.options[optionIndex].click();
      {
        const amount = monthly;
        const label = '$' + amount.toLocaleString('en-US', { maximumFractionDigits: 2, minimumFractionDigits: Number.isInteger(amount) ? 0 : 2 });
        assert.equal(card.price.innerHTML, label + ' <small>/ month</small>');
        assert.equal(card.ratio.textContent, (ratio * multiplier).toLocaleString('en-US') + '× of Chill Mode base capacity');
        assert.equal(card.options[optionIndex].pressed, 'true');
        assert.equal(card.options[1 - optionIndex].pressed, 'false');
        const checkout = new URL(card.action.href);
        assert.equal(checkout.origin, 'https://chilla.beaverlyai.com');
        assert.equal(checkout.pathname, '/');
        assert.equal(checkout.searchParams.get('tier'), card.title);
        assert.equal(checkout.searchParams.get('period'), 'monthly');
        assert.equal(checkout.searchParams.get('capacity_multiplier'), String(multiplier));
      }
    }
  }
});

test('support pricing agrees with the monthly-only purchase surface and preserves annual access', () => {
  const support = readFileSync(new URL('../support/plans-billing-usage.html', import.meta.url), 'utf8');
  assert.match(support, /New purchases are billed monthly/);
  assert.match(support, /<td>Chill Mode<\/td><td>1×<\/td><td>\$8<\/td>/);
  assert.match(support, /Existing annual subscriptions and paid access are unchanged/);
  assert.doesNotMatch(support, /<th>Full year<\/th>|<th>You save<\/th>|choose monthly or annual billing/);
});
