export default { base: "./", build: { target: "chrome91", assetsInlineLimit: 0, chunkSizeWarningLimit: 9000 }, worker: { format: "es" }, esbuild: { supported: { "top-level-await": true } } };
