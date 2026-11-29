import * as THREE from 'three';

export function poleDirection(br) {
  if (!Array.isArray(br) || br.length !== 3 || !br.every(Number.isFinite)) return null;
  const length = Math.hypot(...br);
  return length > 0 && Number.isFinite(length) ? br.map(v => v / length) : null;
}

// Display only: local vertices already use the world axes and are translated
// to the body's centre. The half in +Br is N; the opposite half is S.
export function installPoleColors(material, br, enabled = false) {
  const direction = poleDirection(br);
  if (!direction) return;
  const uniforms = {
    poleEnabled: {value: Boolean(enabled)},
    poleDirection: {value: new THREE.Vector3(...direction)},
    poleNorth: {value: new THREE.Color(0xd9252b)},
    poleSouth: {value: new THREE.Color(0x08090b)}
  };
  material.userData.poles = {uniforms, metalness:material.metalness, roughness:material.roughness};
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vPolePosition;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvPolePosition = position;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
uniform bool poleEnabled;
uniform vec3 poleDirection;
uniform vec3 poleNorth;
uniform vec3 poleSouth;
varying vec3 vPolePosition;`)
      .replace('#include <color_fragment>', `#include <color_fragment>
if (poleEnabled) {
  diffuseColor.rgb = mix(poleSouth, poleNorth, step(0.0, dot(vPolePosition, poleDirection)));
}`);
  };
  material.customProgramCacheKey = () => 'magnet-pole-halves-v1';
  setPoleColors(material, enabled);
}

export function setPoleColors(material, enabled) {
  const poles = material.userData.poles;
  if (!poles) return;
  poles.uniforms.poleEnabled.value = Boolean(enabled);
  material.metalness = enabled ? 0 : poles.metalness;
  material.roughness = enabled ? .8 : poles.roughness;
}
