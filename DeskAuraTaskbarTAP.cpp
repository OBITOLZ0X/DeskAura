// DeskAuraTaskbarTAP.cpp - Safe Windows 11 XAML Diagnostics TAP for taskbar transparency & clean restore.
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
static const GUID IID_IVisualTreeService_ = {
    0xA593B11A, 0xD17F, 0x48BB, {0x8F, 0x66, 0x83, 0x91, 0x07, 0x31, 0xC8, 0xA5}
};
static const GUID IID_IVisualTreeServiceCallback_ = {
    0xAA7A8931, 0x80E4, 0x4FEC, {0x8F, 0x3B, 0x55, 0x3F, 0x87, 0xB4, 0x96, 0x6E}
};
static const GUID IID_IVisualTreeServiceCallback2_ = {
    0xBAD9EB88, 0xAE77, 0x4397, {0xB9, 0x48, 0x5F, 0xA2, 0xDB, 0x0A, 0x19, 0xEA}
};

typedef uint64_t InstanceHandle;

enum VisualMutationType {
    Add = 0,
    Remove = 1
};

enum BaseValueSource {
    BaseValueSourceUnknown = 0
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

struct PropertyChainSource {
    InstanceHandle Handle;
    BSTR TargetType;
    BSTR Name;
    BaseValueSource Source;
    SourceInfo SrcInfo;
};

struct PropertyChainValue {
    unsigned int Index;
    BSTR Type;
    BSTR DeclaringType;
    BSTR ValueType;
    BSTR ItemType;
    BSTR Value;
    BOOL Overridden;
    int64_t MetadataBits;
    BSTR PropertyName;
    unsigned int PropertyChainIndex;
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
    virtual HRESULT STDMETHODCALLTYPE GetEnums(unsigned int* pCount, void** ppEnums) = 0;
    virtual HRESULT STDMETHODCALLTYPE CreateInstance(BSTR typeName, BSTR value, InstanceHandle* pInstanceHandle) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetPropertyValuesChain(
        InstanceHandle instanceHandle,
        unsigned int* pSourceCount,
        PropertyChainSource** ppPropertySources,
        unsigned int* pPropertyCount,
        PropertyChainValue** ppPropertyValues) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetProperty(
        InstanceHandle instanceHandle,
        InstanceHandle propertyValue,
        unsigned int propertyIndex) = 0;
    virtual HRESULT STDMETHODCALLTYPE ClearProperty(
        InstanceHandle instanceHandle,
        unsigned int propertyIndex) = 0;
};

struct IObjectWithSite_ : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SetSite(IUnknown* pUnkSite) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetSite(REFIID riid, void** ppvSite) = 0;
};

struct ModifiedProp {
    InstanceHandle elem;
    unsigned int propIndex;
};

static long g_refCount = 0;
static ModifiedProp g_modified[128];
static int g_modCount = 0;
static CRITICAL_SECTION g_cs;

static void RecordModified(InstanceHandle elem, unsigned int propIndex) {
    for (int i = 0; i < g_modCount; ++i) {
        if (g_modified[i].elem == elem && g_modified[i].propIndex == propIndex) return;
    }
    if (g_modCount < 128) {
        g_modified[g_modCount++] = {elem, propIndex};
    }
}

static bool ReadDesiredState(wchar_t* outHex, size_t cap, bool* outEnabled) {
    *outEnabled = true;
    wcscpy_s(outHex, cap, L"#00000000");

    wchar_t path[MAX_PATH];
    if (GetEnvironmentVariableW(L"LOCALAPPDATA", path, MAX_PATH) == 0)
        return false;
    wcscat_s(path, L"\\DeskAura\\tb_state.txt");
    FILE* f = nullptr;
    if (_wfopen_s(&f, path, L"r, ccs=UTF-8") != 0 || !f)
        return false;
    int enabled = 1;
    wchar_t buf[32] = L"#00000000";
    if (fwscanf_s(f, L"%d %31ls", &enabled, buf, (unsigned)_countof(buf)) >= 1) {
        *outEnabled = (enabled != 0);
        if (buf[0] == L'#') {
            wcscpy_s(outHex, cap, buf);
        }
    }
    fclose(f);
    return true;
}

static void UpdateElementBrush(IVisualTreeService* vts, InstanceHandle elem, bool enabled, const wchar_t* colorHex) {
    if (!vts || !elem) return;
    unsigned int srcCount = 0, propCount = 0;
    PropertyChainSource* sources = nullptr;
    PropertyChainValue* props = nullptr;

    HRESULT hr = vts->GetPropertyValuesChain(elem, &srcCount, &sources, &propCount, &props);
    if (FAILED(hr) || !props) return;

    for (unsigned int i = 0; i < propCount; ++i) {
        if (!props[i].PropertyName) continue;
        if (wcscmp(props[i].PropertyName, L"Background") == 0 ||
            wcscmp(props[i].PropertyName, L"Fill") == 0 ||
            wcscmp(props[i].PropertyName, L"Stroke") == 0) {
            if (enabled) {
                const wchar_t* brushType = L"Windows.UI.Xaml.Media.SolidColorBrush";
                if (props[i].ValueType && wcsstr(props[i].ValueType, L"Microsoft.UI.Xaml")) {
                    brushType = L"Microsoft.UI.Xaml.Media.SolidColorBrush";
                }
                BSTR bType = SysAllocString(brushType);
                BSTR bVal = SysAllocString(colorHex);
                InstanceHandle brushHandle = 0;
                if (SUCCEEDED(vts->CreateInstance(bType, bVal, &brushHandle)) && brushHandle) {
                    if (SUCCEEDED(vts->SetProperty(elem, brushHandle, props[i].Index))) {
                        RecordModified(elem, props[i].Index);
                    }
                }
                SysFreeString(bType);
                SysFreeString(bVal);
            } else {
                vts->ClearProperty(elem, props[i].Index);
            }
        }
    }

    if (sources) {
        for (unsigned int i = 0; i < srcCount; ++i) {
            SysFreeString(sources[i].TargetType);
            SysFreeString(sources[i].Name);
            SysFreeString(sources[i].SrcInfo.FileName);
            SysFreeString(sources[i].SrcInfo.Hash);
        }
        CoTaskMemFree(sources);
    }
    if (props) {
        for (unsigned int i = 0; i < propCount; ++i) {
            SysFreeString(props[i].Type);
            SysFreeString(props[i].DeclaringType);
            SysFreeString(props[i].ValueType);
            SysFreeString(props[i].ItemType);
            SysFreeString(props[i].Value);
            SysFreeString(props[i].PropertyName);
        }
        CoTaskMemFree(props);
    }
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
    IVisualTreeService* m_vts = nullptr;

public:
    DeskAuraTAP() { InterlockedIncrement(&g_refCount); }
    ~DeskAuraTAP() {
        if (m_vts) {
            m_vts->UnadviseVisualTreeChange(static_cast<IVisualTreeServiceCallback*>(this));
            m_vts->Release();
            m_vts = nullptr;
        }
        if (m_site) m_site->Release();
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
        if (m_site) {
            m_site->Release();
            m_site = nullptr;
        }
        if (!pUnkSite) return S_OK;
        m_site = pUnkSite;
        m_site->AddRef();

        IVisualTreeService* vts = nullptr;
        if (SUCCEEDED(pUnkSite->QueryInterface(IID_IVisualTreeService_, (void**)&vts)) && vts) {
            m_vts = vts;
            vts->AdviseVisualTreeChange(static_cast<IVisualTreeServiceCallback*>(this));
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
        if (mutationType == Add && m_vts) {
            const wchar_t* nameStr = element.Name ? element.Name : L"";
            if (IsTargetBackgroundName(nameStr)) {
                EnterCriticalSection(&g_cs);
                bool enabled = true;
                wchar_t colorHex[32];
                ReadDesiredState(colorHex, _countof(colorHex), &enabled);
                UpdateElementBrush(m_vts, element.Handle, enabled, colorHex);
                if (!enabled) g_modCount = 0;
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
