import { applyPreviewTheme } from '../previewTheme';
import { createApp } from 'vue';
import App from '@dashboard/App.vue';
import '@dashboard/styles/hud.css';
import { resetScenario } from '@dashboard/storybook/daemon.fixture';
import { useAvatarSet } from '@dashboard/composables/useAvatarSet';

applyPreviewTheme();
resetScenario('conversation');
useAvatarSet().selectAvatarSet('editorial');
createApp(App).mount('#app');
