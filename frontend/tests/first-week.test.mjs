import test from 'node:test';
import assert from 'node:assert/strict';

const { firstWeekSteps, FIRST_WEEK_CONNECTIONS } = await import('../src/app/core/home/first-week.ts');

test('a new member has all three steps to do', () => {
  const steps = firstWeekSteps({ photo: false, courts: false, connections: 0, posts: 0 });
  assert.deepEqual(steps.map((s) => [s.key, s.done]), [['profile', false], ['connect', false], ['post', false]]);
  assert.deepEqual(steps[2].params, { compose: 'hello' });
});

test('steps tick off from what the member has done', () => {
  const steps = firstWeekSteps({ photo: true, courts: true, connections: FIRST_WEEK_CONNECTIONS, posts: 1 });
  assert.ok(steps.every((s) => s.done));
});

test('photo without courts is not done; connections count towards the goal', () => {
  const steps = firstWeekSteps({ photo: true, courts: false, connections: 1, posts: 0 });
  assert.equal(steps[0].done, false);
  assert.equal(steps[1].done, false);
  assert.match(steps[1].hint, /1 of 3 so far; 2 more/);
});

const { needsProfileSetup, addCourt, PROFILE_SETUP_KEY } = await import('../src/app/core/home/first-week.ts');

test('the setup step shows until the member has a photo and a court, or has saved or skipped it', () => {
  const base = { photo: false, courts: 0, superuser: false, canEdit: true, done: false };
  assert.equal(needsProfileSetup(base), true);
  assert.equal(needsProfileSetup({ ...base, photo: true }), true);
  assert.equal(needsProfileSetup({ ...base, courts: 1 }), true);
  assert.equal(needsProfileSetup({ ...base, photo: true, courts: 1 }), false);
  assert.equal(needsProfileSetup({ ...base, done: true }), false);
  assert.equal(needsProfileSetup({ ...base, superuser: true }), false);
  assert.equal(needsProfileSetup({ ...base, canEdit: false }), false);
  assert.equal(PROFILE_SETUP_KEY('u1'), 'vs-profile-setup-done:u1');
});

test('a typed court is tidied and never added twice', () => {
  assert.deepEqual(addCourt([], '  Allahabad   High Court '), ['Allahabad High Court']);
  assert.deepEqual(addCourt(['Allahabad High Court'], 'allahabad high court'), ['Allahabad High Court']);
  assert.deepEqual(addCourt(['High Court'], '   '), ['High Court']);
  assert.equal(addCourt([], 'x'.repeat(200))[0].length, 120);
});
