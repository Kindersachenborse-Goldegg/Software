import { Injectable } from "@angular/core";

@Injectable({
    providedIn: 'root',
})
export class SoundService {
    private audioUrls = {
        "ok": "/ok.mp3",
        "error": "/error.mp3",
        "pop": "/pop.mp3"
    }

    private audio: { [index: string]: HTMLAudioElement } = {}

    private canVibrate = navigator.vibrate instanceof Function;

    constructor() {
        for (const [key, url] of Object.entries(this.audioUrls)) {
            this.audio[key] = new Audio(url),
                this.audio[key].load();
        }
    }

    private play(name: keyof (typeof this.audioUrls), vibration: number | number[]) {
        this.audio[name].currentTime = 0;
        this.audio[name].play()

        if (this.canVibrate) {
            navigator.vibrate(vibration)
        }
    }

    public playOk() {
        this.play("ok", [100])
    }

    public playErr() {
        this.play("error", [200, 50, 200])
    }

    public playPop() {
        this.play("pop", [50])
    }
}