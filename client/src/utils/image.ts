export const MAX_LONG_SIDE = 1280
export const MAX_BYTES = 5 * 1024 * 1024
export const QUALITIES = [0.8, 0.7, 0.6, 0.5, 0.4]

export class PhotoTooLargeError extends Error {}

export type Bitmap = { width: number; height: number }
export type Deps = {
  decode: (file: Blob) => Promise<Bitmap>
  encode: (bmp: Bitmap, width: number, height: number, quality: number) => Promise<Blob>
}

export function fitSize(w: number, h: number, maxSide = MAX_LONG_SIDE) {
  const long = Math.max(w, h)
  if (long <= maxSide) return { width: w, height: h }
  const s = maxSide / long
  return { width: Math.round(w * s), height: Math.round(h * s) }
}

// 'from-image' tells the browser to apply the EXIF rotation while decoding.
export const decodeOriented = (file: Blob) =>
  createImageBitmap(file, { imageOrientation: 'from-image' })

// Drawing to a canvas and re-encoding writes a brand-new JPEG with no EXIF, so GPS is gone.
export async function encodeJpeg(bmp: Bitmap, width: number, height: number, quality: number): Promise<Blob> {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('no_canvas')
  ctx.drawImage(bmp as unknown as CanvasImageSource, 0, 0, width, height)
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('encode_failed'))), 'image/jpeg', quality),
  )
}

export async function compressImage(
  file: Blob,
  deps: Deps = { decode: decodeOriented, encode: encodeJpeg },
): Promise<File> {
  const bmp = await deps.decode(file)
  const { width, height } = fitSize(bmp.width, bmp.height)
  for (const q of QUALITIES) {
    const blob = await deps.encode(bmp, width, height, q)
    if (blob.size <= MAX_BYTES) return new File([blob], 'leaf.jpg', { type: 'image/jpeg' })
  }
  throw new PhotoTooLargeError()
}

/** A 96 px JPEG as a data URL for a thumbnail; null if the browser cannot make one. */
export async function makeThumb(file: Blob, deps: Pick<Deps, 'decode'> = { decode: decodeOriented }): Promise<string | null> {
  try {
    const bmp = await deps.decode(file)
    const { width, height } = fitSize(bmp.width, bmp.height, 96)
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    if (!ctx) return null
    ctx.drawImage(bmp as unknown as CanvasImageSource, 0, 0, width, height)
    return canvas.toDataURL('image/jpeg', 0.6)
  } catch {
    return null
  }
}
