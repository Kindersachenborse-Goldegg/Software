import { Injectable } from "@angular/core";

@Injectable({
    providedIn: 'root',
})
export class PrintService {
    public print(url: string) {
        const iframe = document.createElement("iframe");
        iframe.src = url;
        iframe.style = "display: none;"

        iframe.addEventListener("load", (ev) => {
            iframe.contentWindow?.print()
            setTimeout(() => {
                document.body.removeChild(iframe);
            }, 20)
        })

        document.body.appendChild(iframe)
    }
}