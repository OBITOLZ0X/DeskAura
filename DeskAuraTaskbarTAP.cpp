// DeskAuraTaskbarTAP.cpp - Safe Windows 11 XAML Diagnostics TAP using IUIElement::put_Opacity.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <ole2.h>
#include <stdint.h>
#include <stdio.h>
#include <wchar.h>

// {8E4B7F2A-3C1D-4E9A-9B01-7D2F4A1C8801}
static const GUID CLSID_DeskAuraTAP = {
    0x8E4B7F2A, 0x3C1D, 0x4E9A, {0x9B, 0x01, 0x7D, 0x2F, 0x4A, 0x1C, 0x88, 0x01}
};

static const GUID IID_IObjectWithSite_ = {
    0xFC4801A3, 0x2BA9, 0x11CF, {0xA2, 0x29, 0x00, 0xAA, 0x00, 0x3D, 0x73, 0x52}
};
static const GUID IID_IXamlDiagnostics_ = {
    0x18C9E2B6, 0x3F43, 0x4116, {0x9F, 0x2B, 0xFF, 0x93, 0x5D, 0x77, 0x70, 0xD7}
};
static const GUID IID_IVisualTreeService_ = {
    0xA593B11A, 0xD17F, 0x48BB, {0x8F, 0x66, 0x83, 0x91, 0x07, 0x31, 0xC8, 0xA5}
};
static const GUID IID_IVisualTreeServiceCallback_ = {
    0xAA7A8931, 0x80E4, 0x4FEC, {0x8F, 0x3B, 0x55, 0x3F, 0x87, 0xB4, 0x96, 0x6E}
};
static const GUID IID_IVisualTreeServiceCallback2_ = {
    0xBAD9EB88, 0xAE77, 0x4397, {0xB9, 0x48, 0x5F, 0xA2, 0xDB, 0x0A, 0x19, 0xEA}
};
static const GUID IID_IUIElement_ = {
    0x676D0BE9, 0xB65C, 0x41C6, {0xBA, 0x40, 0x58, 0xCF, 0x87, 0xF2, 0x01, 0xC1}
};

typedef uint64_t InstanceHandle;

enum VisualMutationType {
    Add = 0,
    Remove = 1
};

struct SourceInfo {
    BSTR FileName;
    unsigned int LineNumber;
    unsigned int ColumnNumber;
    unsigned int CharPosition;
    BSTR Hash;
};

struct ParentChildRelation {
    InstanceHandle Parent;
    InstanceHandle Child;
    unsigned int ChildIndex;
};

struct VisualElement {
    InstanceHandle Handle;
    SourceInfo SrcInfo;
    BSTR Type;
    BSTR Name;
    unsigned int NumChildren;
};

struct IInspectable_ : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE GetIids(ULONG* iidCount, IID** iids) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetRuntimeClassName(void** className) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetTrustLevel(int* trustLevel) = 0;
};

struct IUIElement_ : public IInspectable_ {
    virtual HRESULT STDMETHODCALLTYPE get_DesiredSize(void* value) = 0;
    virtual HRESULT STDMETHODCALLTYPE get_AllowDrop(boolean* value) = 0;
    virtual HRESULT STDMETHODCALLTYPE put_AllowDrop(boolean value) = 0;
    virtual HRESULT STDMETHODCALLTYPE get_Opacity(double* value) = 0;
    virtual HRESULT STDMETHODCALLTYPE put_Opacity(double value) = 0;
};

struct IXamlDiagnostics_ : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE GetDispatcher(IInspectable_** ppDispatcher) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetUiLayer(IInspectable_** ppLayer) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetApplication(IInspectable_** ppApplication) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetIInspectableFromHandle(InstanceHandle instanceHandle, IInspectable_** ppInstance) = 0;
};

struct IVisualTreeServiceCallback : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE OnVisualTreeChange(
        ParentChildRelation relation,
        VisualElement element,
        VisualMutationType mutationType) = 0;
};

struct IVisualTreeServiceCallback2 : public IVisualTreeServiceCallback {
    virtual HRESULT STDMETHODCALLTYPE OnElementStateChanged(
        InstanceHandle element,
        int elementState,
        LPCWSTR context) = 0;
};

struct IVisualTreeService : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE AdviseVisualTreeChange(IVisualTreeServiceCallback* pCallback) = 0;
    virtual HRESULT STDMETHODCALLTYPE UnadviseVisualTreeChange(IVisualTreeServiceCallback* pCallback) = 0;
};

struct IObjectWithSite_ : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SetSite(IUnknown* pUnkSite) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetSite(REFIID riid, void** ppvSite) = 0;
};

static long g_refCount = 0;
static CRITICAL_SECTION g_cs;

static bool ReadDesiredEnabled() {
    wchar_t path[MAX_PATH];
    if (GetEnvironmentVariableW(L"LOCALAPPDATA", path, MAX_PATH) == 0)
        return true;
    wcscat_s(path, L"\\DeskAura\\tb_state.txt");
    FILE* f = nullptr;
    if (_wfopen_s(&f, path, L"r, ccs=UTF-8") != 0 || !f)
        return true;
    int enabled = 1;
    wchar_t buf[32] = L"#00000000";
    fwscanf_s(f, L"%d %31ls", &enabled, buf, (unsigned)_countof(buf));
    fclose(f);
    return enabled != 0;
}

static bool IsTargetBackgroundName(const wchar_t* name) {
    if (!name) return false;
    return wcscmp(name, L"BackgroundFill") == 0 ||
           wcscmp(name, L"BackgroundStroke") == 0 ||
           wcscmp(name, L"BackgroundControl") == 0 ||
           wcscmp(name, L"AugmentedBackdrop") == 0;
}

class DeskAuraTAP : public IObjectWithSite_, public IVisualTreeServiceCallback2 {
    long m_ref = 1;
    IUnknown* m_site = nullptr;
    IXamlDiagnostics_* m_diag = nullptr;
    IVisualTreeService* m_vts = nullptr;

public:
    DeskAuraTAP() { InterlockedIncrement(&g_refCount); }
    ~DeskAuraTAP() {
        if (m_vts) {
            m_vts->UnadviseVisualTreeChange(static_cast<IVisualTreeServiceCallback*>(this));
            m_vts->Release();
            m_vts = nullptr;
        }
        if (m_diag) { m_diag->Release(); m_diag = nullptr; }
        if (m_site) { m_site->Release(); m_site = nullptr; }
        InterlockedDecrement(&g_refCount);
    }

    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IObjectWithSite_)) {
            *ppv = static_cast<IObjectWithSite_*>(this);
        } else if (IsEqualIID(riid, IID_IVisualTreeServiceCallback_) || IsEqualIID(riid, IID_IVisualTreeServiceCallback2_)) {
            *ppv = static_cast<IVisualTreeServiceCallback2*>(this);
        } else {
            *ppv = nullptr;
            return E_NOINTERFACE;
        }
        AddRef();
        return S_OK;
    }

    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&m_ref); }
    ULONG STDMETHODCALLTYPE Release() override {
        long r = InterlockedDecrement(&m_ref);
        if (r == 0) delete this;
        return r;
    }

    HRESULT STDMETHODCALLTYPE SetSite(IUnknown* pUnkSite) override {
        if (m_vts) {
            m_vts->UnadviseVisualTreeChange(static_cast<IVisualTreeServiceCallback*>(this));
            m_vts->Release();
            m_vts = nullptr;
        }
        if (m_diag) { m_diag->Release(); m_diag = nullptr; }
        if (m_site) { m_site->Release(); m_site = nullptr; }
        if (!pUnkSite) return S_OK;

        m_site = pUnkSite;
        m_site->AddRef();

        pUnkSite->QueryInterface(IID_IXamlDiagnostics_, (void**)&m_diag);
        if (SUCCEEDED(pUnkSite->QueryInterface(IID_IVisualTreeService_, (void**)&m_vts)) && m_vts) {
            m_vts->AdviseVisualTreeChange(static_cast<IVisualTreeServiceCallback*>(this));
        }
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetSite(REFIID riid, void** ppvSite) override {
        if (!m_site) return E_FAIL;
        return m_site->QueryInterface(riid, ppvSite);
    }

    HRESULT STDMETHODCALLTYPE OnVisualTreeChange(
        ParentChildRelation,
        VisualElement element,
        VisualMutationType mutationType) override {
        if (mutationType == Add && m_diag) {
            const wchar_t* nameStr = element.Name ? element.Name : L"";
            if (IsTargetBackgroundName(nameStr)) {
                EnterCriticalSection(&g_cs);
                bool enabled = ReadDesiredEnabled();
                IInspectable_* insp = nullptr;
                if (SUCCEEDED(m_diag->GetIInspectableFromHandle(element.Handle, &insp)) && insp) {
                    IUIElement_* uiElem = nullptr;
                    if (SUCCEEDED(insp->QueryInterface(IID_IUIElement_, (void**)&uiElem)) && uiElem) {
                        uiElem->put_Opacity(enabled ? 0.0 : 1.0);
                        uiElem->Release();
                    }
                    insp->Release();
                }
                LeaveCriticalSection(&g_cs);
            }
        }
        SysFreeString(element.Type);
        SysFreeString(element.Name);
        SysFreeString(element.SrcInfo.FileName);
        SysFreeString(element.SrcInfo.Hash);
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE OnElementStateChanged(
        InstanceHandle, int, LPCWSTR) override {
        return S_OK;
    }
};

class ClassFactory : public IClassFactory {
    long m_ref = 1;
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IClassFactory)) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&m_ref); }
    ULONG STDMETHODCALLTYPE Release() override {
        long r = InterlockedDecrement(&m_ref);
        if (r == 0) delete this;
        return r;
    }
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* pOuter, REFIID riid, void** ppv) override {
        if (pOuter) return CLASS_E_NOAGGREGATION;
        DeskAuraTAP* tap = new DeskAuraTAP();
        HRESULT hr = tap->QueryInterface(riid, ppv);
        tap->Release();
        return hr;
    }
    HRESULT STDMETHODCALLTYPE LockServer(BOOL) override { return S_OK; }
};

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    if (!IsEqualCLSID(rclsid, CLSID_DeskAuraTAP)) return CLASS_E_CLASSNOTAVAILABLE;
    ClassFactory* cf = new ClassFactory();
    HRESULT hr = cf->QueryInterface(riid, ppv);
    cf->Release();
    return hr;
}

STDAPI DllCanUnloadNow(void) {
    return g_refCount == 0 ? S_OK : S_FALSE;
}

BOOL APIENTRY DllMain(HMODULE, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        InitializeCriticalSection(&g_cs);
    } else if (reason == DLL_PROCESS_DETACH) {
        DeleteCriticalSection(&g_cs);
    }
    return TRUE;
}
