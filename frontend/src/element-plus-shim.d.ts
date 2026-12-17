// Compatibility shim for filesystems where npm package export metadata is not
// resolved by vue-tsc. Runtime imports still use the installed Element Plus.
declare module 'element-plus' {
  const ElementPlus: any
  export default ElementPlus
  export const ElMessage: any
  export const ElMessageBox: any
}
