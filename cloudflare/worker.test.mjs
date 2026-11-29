// SPDX-License-Identifier: MPL-2.0
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {DatabaseSync} from "node:sqlite";
import test from "node:test";
import worker from "./worker.mjs";

test("validates, deduplicates daily country counts, ignores stale revisions and expires data", async () => {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("./schema.sql", import.meta.url), "utf8"));
  const env = {
    LIMITER: {limit: async () => ({success: true})},
    DB: {
      prepare: sql => ({
        bind: (...args) => () => db.prepare(sql).run(...args),
        run: () => db.prepare(sql).run(),
      }),
      batch: statements => statements.map(s => typeof s === "function" ? s() : s.run()),
    },
  };
  const pair = await crypto.subtle.generateKey("Ed25519", true, ["sign", "verify"]);
  const publicKey = Buffer.from(await crypto.subtle.exportKey("raw", pair.publicKey)).toString("hex");
  const report = {schema: 1, day: new Date().toISOString().slice(0,10), version: "2.1.0",
    installation: publicKey, revision: 2,
    device: {windows: "11/26100", language: "en-US", width: 5, height: 3},
    groups: {"HEARTOPIA/KEYS_22": {attempt: 2, started: 1}}};
  async function send(body, country = "SG", sign = true, signedBody = body) {
    const bytes = Buffer.concat([Buffer.from("Maestro/report/v1\0"), Buffer.from(JSON.stringify(signedBody))]);
    const headers = {"content-type": "application/json"};
    if (sign) headers["X-Maestro-Signature"] = Buffer.from(await crypto.subtle.sign("Ed25519", pair.privateKey, bytes)).toString("hex");
    const request = new Request("https://local.test/report", {
      method: "POST", headers, body: JSON.stringify(body),
    });
    request.cf = {country};
    return (await worker.fetch(request, env)).status;
  }
  assert.equal(await send(report, "SG", false), 401);
  assert.equal(await send({...report, revision: 3}, "SG", true, report), 401);
  assert.equal(db.prepare("SELECT count(*) AS n FROM daily").get().n, 0);
  assert.equal(await send({...report, song: "private.mid"}), 400);
  assert.equal(await send({...report, groups: {"HEARTOPIA/KEYS_22": {file: "private.mid"}}}), 400);
  assert.equal(await send(report), 204);
  assert.equal(await send(report), 204);
  assert.equal(await send({...report, revision: 1, groups: {}}, "US"), 204);
  assert.equal(db.prepare("SELECT revision FROM daily").get().revision, 2);
  assert.equal(db.prepare("SELECT sum(installs) AS n FROM countries").get().n, 1);
  assert.equal(db.prepare("SELECT country FROM countries").get().country, "SG");
  const prefs = {note_preview: true, theme: "dark", fullscreen: false, auto_minimize: true,
    play_key: "f2", stop_key: "f3", emergency_stop_key: "escape"};
  const current = {...report, schema: 2, revision: 3,
    device: {...report.device, preferences: prefs, activity: {kofi: 1, sessions: 1, sessions_one: 1,
      closed_session_errors: 1, error_midi_read: 1}},
    groups: {"HEARTOPIA/KEYS_22": {attempt: 2, started: 2, double_click: 1, play_button: 1, preview_on: 2}}};
  assert.equal(await send(current), 204);
  assert.equal(await send(current), 204);
  assert.equal(await send({...current, device: {...current.device, preferences: {...prefs, play_key: "private text"}}}), 400);
  assert.equal(await send({...current, device: {...current.device, activity: {error_message: "private text"}}}), 400);
  assert.equal(await send({...current, device: {...current.device, preferences: {...prefs, note_preview: "true"}}}), 400);
  const queries = readFileSync(new URL("./queries.sql", import.meta.url), "utf8").replace(/^--.*$/gm, "").split(";").filter(q => q.trim());
  const results = queries.map(q => db.prepare(q).all());
  assert.equal(results.flat().find(r => r.note_preview === "preview_on").attempts, 2);
  assert.equal(results.flat().find(r => r.metric === "kofi").total, 1);
  assert.equal(results.flat().find(r => r.errors_per_closed_session !== undefined).errors_per_closed_session, 1);
  db.exec("UPDATE daily SET day=date('now','-90 days'); UPDATE countries SET day=date('now','-90 days')");
  await worker.scheduled({}, env);
  assert.equal(db.prepare("SELECT count(*) AS n FROM daily").get().n, 0);
  assert.equal(db.prepare("SELECT count(*) AS n FROM countries").get().n, 0);
  db.close();
});
