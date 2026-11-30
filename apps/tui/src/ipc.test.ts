import { expect, test } from "bun:test"
import { mkdtemp, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { Ipc, type Notification } from "./ipc"

async function withWorker(output: string, notify: Notification, run: (ipc: Ipc) => Promise<void>) {
  const directory = await mkdtemp(join(tmpdir(), "openpilot-ipc-"))
  const script = join(directory, "worker.ts")
  await writeFile(script, `let sent = false
for await (const chunk of Bun.stdin.stream()) {
  if (!sent) console.log(${JSON.stringify(output)})
  sent = true
}
`)
  const ipc = new Ipc(notify, [process.execPath, script])
  try { await run(ipc) } finally {
    await ipc.close()
    await rm(directory, { recursive: true, force: true })
  }
}

test("a failed UI notification does not interrupt RPC replies", async () => {
  await withWorker(
    '{"jsonrpc":"2.0","version":1,"method":"test.notification"}\n{"jsonrpc":"2.0","version":1,"id":1,"result":"ok"}',
    () => { throw new Error("A view failed to render") },
    async ipc => { expect(await ipc.call<string>("test")).toBe("ok") },
  )
})

test("a broken protocol rejects existing and subsequent RPC calls", async () => {
  await withWorker("invalid frame", () => {}, async ipc => {
    await expect(ipc.call("test")).rejects.toThrow("Invalid response")
    await expect(ipc.call("test.again")).rejects.toThrow("connection closed")
  })
})
