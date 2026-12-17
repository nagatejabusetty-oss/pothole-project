// One DeviceMotion event -> one sample in the backend's units.
//   ax ay az        = acceleration WITHOUT gravity (m/s²)
//   grav_x/y/z      = accelerationIncludingGravity - acceleration
//   gx gy gz        = rotationRate in rad/s (phone gives deg/s): beta -> x, gamma -> y, alpha -> z
export const DEG2RAD = Math.PI / 180;

export function motionSupported() {
  return typeof window !== "undefined" && typeof window.DeviceMotionEvent !== "undefined";
}

export function motionToSample(e) {
  const a = e.acceleration;
  if (!a || a.x == null || a.y == null || a.z == null) return null; // phone has no gravity-free sensor
  const g = e.accelerationIncludingGravity ?? { x: a.x, y: a.y, z: a.z };
  const r = e.rotationRate ?? {};
  return {
    ax: a.x, ay: a.y, az: a.z,
    gx: (r.beta ?? 0) * DEG2RAD, gy: (r.gamma ?? 0) * DEG2RAD, gz: (r.alpha ?? 0) * DEG2RAD,
    grav_x: (g.x ?? a.x) - a.x, grav_y: (g.y ?? a.y) - a.y, grav_z: (g.z ?? a.z) - a.z,
  };
}

// iPhone asks "Allow motion" only from a tap. Other phones: nothing to ask.
export async function askMotionPermission() {
  const D = window.DeviceMotionEvent;
  if (D && typeof D.requestPermission === "function") {
    return (await D.requestPermission()) === "granted";
  }
  return true;
}
