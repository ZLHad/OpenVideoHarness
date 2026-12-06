// Inspect pack exports without exposing Node's globals to the component.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const [pack, core, entry] = process.argv.slice(2);
const context = vm.createContext(Object.create(null), {
  codeGeneration: { strings: false, wasm: false },
  microtaskMode: "afterEvaluate",
});
const modules = new Map();

function moduleFor(id) {
  if (modules.has(id)) return modules.get(id);
  if (!/^(?:lib\/[a-z0-9-]+\.js|[a-z0-9_-]+\/component\.js)$/.test(id)) {
    throw new Error(`unsupported component import ${id}`);
  }
  const external = path.join(pack, id);
  const file = !id.startsWith("lib/") && fs.existsSync(external) ? external : path.join(core, id);
  const mod = new vm.SourceTextModule(fs.readFileSync(file, "utf8"), { context, identifier: id });
  modules.set(id, mod);
  return mod;
}

try {
  const mod = moduleFor(`${entry}/component.js`);
  await mod.link((specifier, parent) => {
    if (!specifier.startsWith("./") && !specifier.startsWith("../")) {
      throw new Error(`component imports must be relative: ${specifier}`);
    }
    return moduleFor(path.posix.normalize(path.posix.join(path.posix.dirname(parent.identifier), specifier)));
  });
  await mod.evaluate({ timeout: 2000 });
  const exports = Object.fromEntries(Object.keys(mod.namespace).map(k => [k, typeof mod.namespace[k]]));
  console.log(JSON.stringify({ exports, defaults: mod.namespace.defaults ?? null }));
} catch (error) {
  console.error(String(error));
  process.exitCode = 1;
}
