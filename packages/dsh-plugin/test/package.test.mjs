import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const root = dirname(dirname(fileURLToPath(import.meta.url)))
const manifest = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))

function includedByPackageFiles(relativePath) {
  return manifest.files.some((entry) => {
    if (entry === relativePath) return true
    if (!entry.includes('*')) return false
    const pattern = new RegExp(
      '^' + entry
        .replace(/[.+^${}()|[\]\\]/g, '\\$&')
        .replaceAll('**', '.*')
        .replaceAll('*', '[^/]*') + '$',
    )
    return pattern.test(relativePath)
  })
}

test('README local images are included in the packed plugin', () => {
  const readme = readFileSync(join(root, 'README.md'), 'utf8')
  const localImages = [...readme.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)]
    .map((match) => match[1])
    .filter((target) => !/^https?:\/\//.test(target))
  assert.ok(localImages.length >= 2, 'expected real DSH screenshots in README')
  for (const image of localImages) {
    assert.equal(existsSync(join(root, image)), true, `missing ${image}`)
    assert.equal(
      includedByPackageFiles(image),
      true,
      `${image} is referenced by README but omitted from package.json files`,
    )
  }
})

test('declared marketplace screenshots exist and are packed for npm', () => {
  const declared = JSON.parse(readFileSync(join(root, 'screenshots.json'), 'utf8'))
  assert.ok(Array.isArray(declared.screenshots))
  assert.ok(declared.screenshots.length >= 1 && declared.screenshots.length <= 8)
  assert.equal(includedByPackageFiles('screenshots.json'), true)
  for (const image of declared.screenshots) {
    assert.equal(existsSync(join(root, image)), true, `missing ${image}`)
    assert.equal(includedByPackageFiles(image), true, `not packed: ${image}`)
  }
})

test('plugin icon is self-contained and embeds the shipped Elefante logo PNG', () => {
  const iconPng = readFileSync(join(root, 'assets/icon-256.png'))
  const iconSvg = readFileSync(join(root, 'icon.svg'), 'utf8')
  assert.equal(iconPng.subarray(1, 4).toString('ascii'), 'PNG')
  assert.equal(iconPng.readUInt32BE(16), 256)
  assert.equal(iconPng.readUInt32BE(20), 256)
  assert.match(iconSvg, /aria-label="Elefante"/)
  assert.match(iconSvg, /<title>Elefante<\/title>/)
  assert.equal(/<desc|little[- ]elephant|Layered memory/i.test(iconSvg), false)
  const embedded = iconSvg.match(/href="data:image\/png;base64,([^"]+)"/)
  assert.ok(embedded, 'icon.svg must embed its PNG')
  assert.deepEqual(Buffer.from(embedded[1], 'base64'), iconPng)
  assert.equal(includedByPackageFiles('icon.svg'), true)
  assert.equal(includedByPackageFiles('assets/icon-256.png'), true)
})
