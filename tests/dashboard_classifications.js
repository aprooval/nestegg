ObjC.import('Foundation');
const argv = ObjC.deepUnwrap($.NSProcessInfo.processInfo.arguments).slice(-2);
const data = JSON.parse(ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(argv[0], $.NSUTF8StringEncoding, null)));
const source = ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(argv[1], $.NSUTF8StringEncoding, null));
const elements = {},
    downloads = [];

function element() {
    return {
        dataset: {},
        style: {},
        classList: {
            toggle() {}
        },
        events: {},
        selects: [],
        clientWidth: 800,
        addEventListener(name, fn) {
            this.events[name] = fn
        },
        setAttribute() {},
        removeAttribute() {},
        querySelector() {
            return element()
        },
        querySelectorAll() {
            return this.selects
        },
        getBoundingClientRect() {
            return {
                width: 800,
                height: 200,
                left: 0,
                top: 0
            }
        },
        showModal() {},
        close() {},
        click() {}
    };
}
const document = {
    getElementById(id) {
        return elements[id] ||= element()
    },
    querySelectorAll() {
        return []
    },
    createElement() {
        return element()
    },
    documentElement: {
        dataset: {}
    }
};
document.getElementById('dashboard-data').textContent = JSON.stringify(data);
const localStorage = {
    getItem() {
        return null
    },
    setItem(k) {
        if (k !== 'nestegg:theme') throw Error('Financial settings in browser storage')
    }
};
const window = {
    addEventListener() {}
};
const URL = {
    createObjectURL(blob) {
        downloads.push(JSON.parse(blob.parts.join('')));
        return 'blob:test'
    },
    revokeObjectURL() {}
};
class Blob {
    constructor(parts) {
        this.parts = parts
    }
}

function setTimeout() {}
const innerWidth = 1000,
    innerHeight = 800;
eval(source);
elements['classify-button'].events.click();
elements['classification-rows'].selects = [{
    dataset: {
        account: 'plan'
    },
    value: 'tax_deferred'
}];
elements['save-classifications'].events.click();
elements['download-settings'].events.click();
elements['download-button'].events.click();
elements['classification-rows'].selects = [{
    dataset: {
        account: 'plan'
    },
    value: 'mixed'
}];
elements['save-classifications'].events.click();
elements['download-settings'].events.click();
JSON.stringify(downloads);
