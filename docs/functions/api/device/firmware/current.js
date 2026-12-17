// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
// SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
//
// The descriptor behind `latest.js`'s "already up to date" answer for a build
// profile with no published image: echoes the device's own `?fullversion=`
// back, so `unisrv` finds the versions equal and leaves it there. `md5`/`size`
// must still be present for `unisrv` to accept it; they describe nothing.
import { cached, jsonResponse } from "../../../_lib/github-releases.js";

export async function onRequestGet(context) {
  const { request, waitUntil } = context;
  const fullversion = new URL(request.url).searchParams.get("fullversion") || "";

  const cache = caches.default;
  const hit = await cache.match(request);
  if (hit) return hit;

  if (!fullversion) {
    return cached(cache, waitUntil, request, jsonResponse(
      { error: "missing required 'fullversion' query param" },
      400,
    ));
  }

  return cached(cache, waitUntil, request, jsonResponse({
    name: fullversion,
    version: fullversion,
    fullversion,
    size: 0,
    md5: "d41d8cd98f00b204e9800998ecf8427e",
    sha256: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    release_notes: { "en-GB": [] },
  }));
}
