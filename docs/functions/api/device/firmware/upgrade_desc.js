// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
// SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
//
import {
  cached,
  extractChecksums,
  extractSection,
  getReleaseById,
  jsonResponse,
} from "../../../_lib/github-releases.js";

export async function onRequestGet(context) {
  const { request, env, waitUntil } = context;
  const url = new URL(request.url);
  const releaseId = url.searchParams.get("id") || "";
  const assetId = url.searchParams.get("asset_id") || "";
  const current = url.searchParams.get("current") || "";

  const cache = caches.default;
  const hit = await cache.match(request);
  if (hit) return hit;

  // `latest.js`'s "already up to date" answer for a build profile with no
  // published image: echoes the device's own fullversion back, so `unisrv`
  // finds the versions equal and leaves it there. `md5`/`size` must still be
  // present for `unisrv` to accept the descriptor; they describe nothing.
  if (current) {
    return cached(cache, waitUntil, request, jsonResponse({
      name: current,
      version: current,
      fullversion: current,
      size: 0,
      md5: "d41d8cd98f00b204e9800998ecf8427e",
      sha256: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      release_notes: { "en-GB": [] },
    }));
  }

  if (!releaseId || !assetId) {
    return cached(cache, waitUntil, request, jsonResponse(
      { error: "missing required 'id'/'asset_id' query params" },
      400,
    ));
  }

  // Resolved directly by id — the exact release/asset `latest.js` already
  // picked for this device, not re-run through `channel`/`build_profile`
  // resolution (see that endpoint for why).
  let release;
  try {
    release = await getReleaseById(releaseId, env);
  } catch (err) {
    const status = err.status || 502;
    return cached(cache, waitUntil, request, jsonResponse({ error: String(err.message || err) }, status));
  }

  const binAsset = release.assets.find((asset) => String(asset.id) === assetId);

  if (!binAsset) {
    return cached(cache, waitUntil, request, jsonResponse(
      { error: `release '${release.tag_name}' has no asset '${assetId}'` },
      404,
    ));
  }

  // `.github/scripts/append_checksums.js` appends these to the release notes
  // at build time — real `md5`/`sha256`, computed once from the `.bin`
  // instead of hashing a ~300MB asset on every device request. Everything
  // else here (`release_notes` in particular) is read straight from the
  // live release body, so it can never go stale the way the static
  // `upgrade_desc.json` release asset this replaced used to.
  const checksums = extractChecksums(release.body, binAsset.name);

  if (!checksums) {
    return cached(cache, waitUntil, request, jsonResponse(
      { error: `release '${release.tag_name}' has no checksums for '${binAsset.name}'` },
      404,
    ));
  }

  let version = (release.name || release.tag_name).replace(/^(?:Rolling:\s*)?v/, "");
  let fullversion = version;

  // The 1.6.0-paxx12-22 release was built with a different versioning scheme
  // than the rest of the 1.6.x series, so we need to hardcode the fullversion
  // for that one release.
  if (version == "1.6.0-paxx12-22") {
    fullversion = "1.6.0.267_20260815150420";
  }

  const body = {
    name: release.name || release.tag_name,
    version,
    fullversion,
    size: checksums.size,
    md5: checksums.md5,
    sha256: checksums.sha256,
    release_notes: {
      "en-GB": extractSection(release.body, "New Features and Key Changes"),
    },
  };

  return cached(cache, waitUntil, request, jsonResponse(body));
}
