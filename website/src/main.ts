import { createApp } from "vue";
import { applyPreviewTheme } from "./previewTheme";
import App from "./App.vue";
import "./style.css";
import { websiteAnalytics } from './analytics';

applyPreviewTheme();
websiteAnalytics.start();

createApp(App).mount("#app");
