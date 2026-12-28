import {Config} from '@remotion/cli/config';

Config.setOverwriteOutput(true);
Config.setColorSpace('bt709'); // the default leaves the colours unlabelled, and other programs show them wrong
Config.setRspack(true); // builds in half the time
