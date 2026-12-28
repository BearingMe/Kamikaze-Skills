import {Composition} from 'remotion';
import {Video} from './Video';

export const Root: React.FC = () => (
  <Composition id="Main" component={Video} width={__WIDTH__} height={__HEIGHT__} fps={__FPS__} durationInFrames={__FRAMES__} />
);
