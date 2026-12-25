// 灯下跑团 · 启动器（安装版 / 绿色版共用）
// 用法：node launcher.mjs [--studio] [--no-open]
// 作用：起本地服务 → 等入口页就绪 → 打开默认浏览器；避免同时起两份服务。
import fs from 'node:fs'
import path from 'node:path'
import http from 'node:http'
import {spawn} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const root = path.dirname(fileURLToPath(import.meta.url))
process.chdir(root)
const studio = process.argv.includes('--studio')
const noOpen = process.argv.includes('--no-open')
const targetFile = studio ? 'campaigns/studio.html' : 'host.html'
const otherFile = studio ? 'host.html' : 'campaigns/studio.html'

function urlFrom(file) {
  try {
    const html = fs.readFileSync(path.join(root, file), 'utf8')
    const m = html.match(/(?:href="|location\.replace\(")(http:\/\/127\.0\.0\.1:\d+\/[^"]*)"/)
    return m ? m[1] : null
  } catch {
    return null
  }
}

function alive(url) {
  return new Promise(resolve => {
    if (!url) return resolve(false)
    let u
    try { u = new URL(url) } catch { return resolve(false) }
    const req = http.get({host: u.hostname, port: Number(u.port), path: '/', timeout: 700}, res => {
      res.resume()
      resolve(true)
    })
    req.on('timeout', () => { req.destroy(); resolve(false) })
    req.on('error', () => resolve(false))
  })
}

function openBrowser(url) {
  if (noOpen) {
    console.log('浏览器地址：' + url)
    return
  }
  const url2 = url.replace(/&/g, '^&')
  try {
    const p = spawn('cmd.exe', ['/c', 'start', '""', '"' + url2 + '"'], {
      detached: true, stdio: 'ignore', windowsHide: true, windowsVerbatimArguments: true
    })
    p.unref()
  } catch {
    console.log('请手动在浏览器打开：' + url)
  }
}

function fileMtime(file) {
  try { return fs.statSync(path.join(root, file)).mtimeMs } catch { return 0 }
}

async function main() {
  const existing = urlFrom(targetFile)
  if (existing && await alive(existing)) {
    console.log('服务已在运行，直接打开：' + existing)
    openBrowser(existing)
    return
  }
  const other = urlFrom(otherFile)
  if (other && await alive(other)) {
    console.log('检测到另一个入口的服务正在运行：' + other)
    console.log('请先关闭那个服务窗口，再重新启动本入口（不要同时运行两份服务）。')
    process.exitCode = 2
    return
  }

  const before = fileMtime(targetFile)
  const args = ['--env-file-if-exists=.env', 'server.mjs']
  if (studio) args.push('--studio')
  console.log('正在启动 灯下跑团……')
  console.log('（服务运行期间请保留本窗口；关闭窗口或按 Ctrl+C 即停止服务）')

  const child = spawn(process.execPath, args, {cwd: root, stdio: 'inherit'})
  let exited = false
  let exitCode = 0
  child.on('exit', code => {
    exited = true
    exitCode = typeof code === 'number' ? code : 0
    process.exitCode = exitCode || 1
  })
  // Ctrl+C 交给子进程退出；本进程等子进程结束后自然退出
  process.on('SIGINT', () => {})

  const deadline = Date.now() + 25000
  let url = null
  while (Date.now() < deadline && !exited) {
    await new Promise(r => setTimeout(r, 250))
    const mtime = fileMtime(targetFile)
    if (mtime && mtime !== before) {
      const u = urlFrom(targetFile)
      if (u && await alive(u)) { url = u; break }
    }
  }
  if (!url && !exited) {
    const u = urlFrom(targetFile)
    if (u && await alive(u)) url = u
  }

  if (url) {
    console.log('已就绪：' + url)
    openBrowser(url)
  } else if (!exited) {
    console.log('服务已启动，但未能自动打开浏览器。可稍候在浏览器访问控制台打印的地址。')
  }

  if (!exited) await new Promise(r => child.once('exit', r))
}

main().catch(err => {
  console.error('启动失败：' + (err && err.message ? err.message : err))
  process.exitCode = 1
})
