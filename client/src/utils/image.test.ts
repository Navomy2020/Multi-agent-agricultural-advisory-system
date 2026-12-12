import { describe, it, expect, vi } from 'vitest'
import { compressImage, decodeOriented, fitSize, MAX_BYTES, PhotoTooLargeError } from './image'

describe('fitSize', () => {
  it('limits a landscape photo to 1280 on the long side', () => {
    expect(fitSize(4000, 3000)).toEqual({ width: 1280, height: 960 })
  })
  it('limits a portrait photo (as after EXIF rotation)', () => {
    expect(fitSize(3000, 4000)).toEqual({ width: 960, height: 1280 })
  })
  it('keeps a small photo as it is', () => {
    expect(fitSize(800, 600)).toEqual({ width: 800, height: 600 })
  })
})

describe('compressImage', () => {
  const bmp = { width: 4000, height: 3000 }
  const blobOf = (n: number) => new Blob([new Uint8Array(n)], { type: 'image/jpeg' })

  it('returns a JPEG under the limit at the fitted size', async () => {
    const encode = vi.fn(async () => blobOf(1000))
    const file = await compressImage(new Blob(['x']), { decode: async () => bmp, encode })
    expect(file.type).toBe('image/jpeg')
    expect(file.size).toBeLessThanOrEqual(MAX_BYTES)
    expect(encode).toHaveBeenCalledWith(bmp, 1280, 960, 0.8)
  })

  it('lowers the quality until the file is small enough', async () => {
    const sizes = [MAX_BYTES + 1, MAX_BYTES + 1, 1000]
    let i = 0
    const encode = vi.fn(async (_b: unknown, _w: number, _h: number, _q: number) => blobOf(sizes[i++]))
    await compressImage(new Blob(['x']), { decode: async () => bmp, encode })
    expect(encode.mock.calls.map((c) => c[3])).toEqual([0.8, 0.7, 0.6])
  })

  it('fails when no quality is small enough', async () => {
    const encode = vi.fn(async () => blobOf(MAX_BYTES + 1))
    await expect(compressImage(new Blob(['x']), { decode: async () => bmp, encode }))
      .rejects.toBeInstanceOf(PhotoTooLargeError)
  })
})

describe('decodeOriented', () => {
  it('asks the browser to apply the EXIF rotation', async () => {
    const spy = vi.fn(async () => ({ width: 1, height: 1 }))
    vi.stubGlobal('createImageBitmap', spy)
    const blob = new Blob(['x'])
    await decodeOriented(blob)
    expect(spy).toHaveBeenCalledWith(blob, { imageOrientation: 'from-image' })
    vi.unstubAllGlobals()
  })
})