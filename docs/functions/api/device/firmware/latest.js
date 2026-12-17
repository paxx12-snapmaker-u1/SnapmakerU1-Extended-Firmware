// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
// SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
// 
import {
  CHANNELS,
  cached,
  findReleaseAsset,
  jsonResponse,
} from "../../../_lib/github-releases.js";

const BIN_ASSET_PREFIX = "U1_";
const BIN_ASSET_SUFFIX = "_upgrade.bin";

// Trims the fractional-seconds/`Z` suffix GitHub timestamps carry, to match
// the plain `YYYY-MM-DDTHH:MM:SS` shape of Snapmaker's own API responses.
function toApiTimestamp(iso) {
  return iso.replace(/\.\d+Z$/, "").replace(/Z$/, "");
}

// Descriptor whose `note` resolves (see `current.js`) to
// the device's own `fullversion`, so `unisrv` sees no newer version and
// never follows `url`.
function upToDate(url, fullversion, buildProfile) {
  const noteUrl = new URL("/api/device/firmware/current", url.origin);
  noteUrl.searchParams.set("fullversion", fullversion);

  return {
    code: 200,
    msg: "success",
    data: {
      id: 0,
      name: fullversion,
      note: noteUrl.toString(),
      url: new URL("/firmware_upgrade", url.origin).toString(),
      status: 200,
      version: fullversion,
      createDate: toApiTimestamp(new Date().toISOString()),
      modifiedDate: toApiTimestamp(new Date().toISOString()),
    },
    notice: `No '${buildProfile}' build is published by this project, so no upgrade is offered for it.`,
  };
}

export async function onRequestGet(context) {
  const { request, env, waitUntil } = context;
  const url = new URL(request.url);
  const channel = (url.searchParams.get("channel") || "stable").toLowerCase();
  const fullversion = url.searchParams.get("fullversion") || "";
  const buildProfile = url.searchParams.get("build_profile") || "extended";
  const buildVersion = url.searchParams.get("build_version") || "";

  const cache = caches.default;
  const hit = await cache.match(request);
  if (hit) return hit;

  if (!CHANNELS.includes(channel)) {
    return cached(cache, waitUntil, request, jsonResponse(
      { code: 400, msg: `invalid channel '${channel}', expected one of: ${CHANNELS.join(", ")}`, data: null },
      400,
    ));
  }

  let release;
  let binAsset;
  let resolvedChannel;
  try {
    ({ release, asset: binAsset, channel: resolvedChannel } = await findReleaseAsset(
      channel, `${BIN_ASSET_PREFIX}${buildProfile}_`, BIN_ASSET_SUFFIX, env,
    ));
  } catch (err) {
    // A profile this project never publishes (a fork's or a local build's,
    // e.g. `extended-<user>`) can be answered as "already up to date" rather
    // than with an error: `unisrv` retries a failed check every 60 seconds for as
    // long as it is connected to the cloud, but rechecks only once a day
    // after its own fullversion comes back as the latest one.
    // Off unless `NO_ASSET_UP_TO_DATE=1` (or `true`) is set in Cloudflare.
    const upToDateEnabled = ["1", "true"].includes(env.NO_ASSET_UP_TO_DATE);
    if (err.noAsset && fullversion && upToDateEnabled) {
      return cached(cache, waitUntil, request, jsonResponse(upToDate(url, fullversion, buildProfile)));
    }
    const status = err.status || 502;
    return cached(cache, waitUntil, request, jsonResponse({ code: status, msg: String(err.message || err), data: null }, status));
  }

  let newVersion = (release.name || release.tag_name).replace(/^(?:Rolling:\s*)?v/, "");

  // `upgrade_desc.js` builds this descriptor dynamically from the same
  // release, rather than us pointing at a static `_upgrade_desc.json`
  // release asset — see that endpoint for why. Pinned to the exact
  // `release`/`binAsset` we just resolved (by id, not `channel`/
  // `build_profile` again) so it can't drift onto a different release if
  // a new one gets published between this request and the device following
  // `note` — a plain re-run of channel resolution could otherwise pick
  // something newer for `testing`/`stable`.
  const noteUrl = new URL("/api/device/firmware/upgrade_desc", url.origin);
  noteUrl.searchParams.set("id", release.id);
  noteUrl.searchParams.set("asset_id", binAsset.id);

  const body = {
    code: 200,
    msg: "success",
    data: {
      id: release.id,
      name: release.name || release.tag_name,
      note: noteUrl.toString(),
      url: binAsset.browser_download_url,
      status: 200,
      version: newVersion,
      createDate: toApiTimestamp(release.created_at),
      modifiedDate: toApiTimestamp(release.published_at || release.created_at),
    },
  };

  // Kept out of `msg` (left exactly `success`, as stock `unisrv` gets it
  // from Snapmaker's own API) so only our own quick action surfaces it.
  if (resolvedChannel !== channel) {
    body.notice = `No '${buildProfile}' build is published on the '${channel}' channel; offering the '${resolvedChannel}' build instead.`;
  }

  return cached(cache, waitUntil, request, jsonResponse(body));
}
