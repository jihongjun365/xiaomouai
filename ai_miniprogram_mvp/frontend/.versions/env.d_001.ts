/// <reference types="@dcloudio/types" />

// Vue 单文件组件类型声明，使 TypeScript 能正确识别 *.vue 文件。
declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

// 全局 uni-app 编译期常量（由 vite-plugin-uni 自动注入），此处仅做类型声明避免 TS 报错。
declare const __UNI_FEATURE_WX__: boolean
