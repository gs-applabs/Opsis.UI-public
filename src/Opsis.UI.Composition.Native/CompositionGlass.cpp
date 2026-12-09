// SPDX-License-Identifier: MIT
// Independent Windows DirectComposition renderer. No desktop capture or third-party DLLs.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <initguid.h>
#include <d3d11.h>
#include <dxgi.h>
#include <dxgi1_4.h>
#include <cstdint>
#include <dcomp.h>
#include <d2d1_1.h>
#include <d2d1_1helper.h>
#include <d2d1effects.h>
#include <d2d1effects_1.h>
#include <wrl/client.h>
#include <memory>
#include <algorithm>
#include <cmath>
#include <new>

using Microsoft::WRL::ComPtr;
struct Device {
    ComPtr<ID3D11Device> d3d;
    ComPtr<IDCompositionDevice> composition;
    ComPtr<ID2D1DeviceContext> draw;
    ComPtr<ID2D1Bitmap1> grain;
};
struct Pane {
    Device* device{};
    ComPtr<IDCompositionTarget> target;
    ComPtr<IDCompositionVisual> visual;
    ComPtr<IDCompositionSurface> surface;
    UINT width{}, height{};
    ComPtr<ID2D1Bitmap1> backdrop;
    float blur{}, refraction{}, dispersion{}, texture{}, depth{}, light{}, lightX{.5f}, lightY{.5f};
    ~Pane() { if (target && device) { target->SetRoot(nullptr); device->composition->Commit(); } }
};
#define API extern "C" __declspec(dllexport) HRESULT WINAPI
#define TRY_HR(x) do { HRESULT hr_ = (x); if (FAILED(hr_)) return hr_; } while (0)

API OG_CreateDevice(BOOL allowSoftware, void** result, BOOL* hardware) {
    if (!result || !hardware) return E_POINTER;
    *result = nullptr; *hardware = FALSE;
    std::unique_ptr<Device> d(new (std::nothrow) Device());
    if (!d) return E_OUTOFMEMORY;
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
        D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION,
        d->d3d.GetAddressOf(), nullptr, nullptr);
    if (SUCCEEDED(hr)) *hardware = TRUE;
    else if (allowSoftware) hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr,
        D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION,
        d->d3d.ReleaseAndGetAddressOf(), nullptr, nullptr);
    if (FAILED(hr)) return hr;
    ComPtr<IDXGIDevice> dxgi;
    TRY_HR(d->d3d.As(&dxgi));
    TRY_HR(DCompositionCreateDevice(dxgi.Get(), IID_PPV_ARGS(d->composition.GetAddressOf())));
    ComPtr<ID2D1Factory1> factory;
    D2D1_FACTORY_OPTIONS options{};
    TRY_HR(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1),
        &options, reinterpret_cast<void**>(factory.GetAddressOf())));
    ComPtr<ID2D1Device> d2d;
    TRY_HR(factory->CreateDevice(dxgi.Get(), d2d.GetAddressOf()));
    TRY_HR(d2d->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, d->draw.GetAddressOf()));
    *result = d.release();
    return S_OK;
}
API OG_CreatePane(void* device, HWND hwnd, void** result) {
    if (!result) return E_POINTER;
    *result = nullptr;
    if (!device || !IsWindow(hwnd)) return E_INVALIDARG;
    DWORD pid{}; GetWindowThreadProcessId(hwnd, &pid);
    if (pid != GetCurrentProcessId()) return E_ACCESSDENIED;
    auto d = static_cast<Device*>(device);
    std::unique_ptr<Pane> p(new (std::nothrow) Pane());
    if (!p) return E_OUTOFMEMORY;
    p->device = d;
    TRY_HR(d->composition->CreateTargetForHwnd(hwnd, TRUE, p->target.GetAddressOf()));
    TRY_HR(d->composition->CreateVisual(p->visual.GetAddressOf()));
    TRY_HR(p->target->SetRoot(p->visual.Get()));
    TRY_HR(d->composition->Commit());
    *result = p.release();
    return S_OK;
}
static float unit(float v) { return std::isfinite(v) ? std::clamp(v, 0.f, 1.f) : 0.f; }

// Upload only host-authorized BGRA premultiplied pixels. No screen capture.
API OG_SetBackdrop(void* pane, const void* pixels, UINT w, UINT h, UINT stride) {
    if (!pane) return E_INVALIDARG;
    auto p = static_cast<Pane*>(pane);
    if (!pixels) { p->backdrop.Reset(); return S_OK; }
    if (!w || !h || w > 1024 || h > 1024 || stride != w*4) return E_INVALIDARG;
    auto properties = D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_NONE,
        D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED),96,96);
    ComPtr<ID2D1Bitmap1> image;
    TRY_HR(p->device->draw->CreateBitmap(D2D1::SizeU(w,h),pixels,stride,&properties,image.GetAddressOf()));
    p->backdrop = image;
    return S_OK;
}
API OG_SetOptics(void* pane, float blur, float refraction) {
    if (!pane) return E_INVALIDARG;
    auto p = static_cast<Pane*>(pane);
    p->blur = std::isfinite(blur) ? std::clamp(blur,0.f,24.f) : 0.f;
    p->refraction = unit(refraction);
    return S_OK;
}

API OG_SetFinish(void* pane,float dispersion,float texture,float depth,float light,float x,float y) {
    if (!pane) return E_INVALIDARG;
    auto p = static_cast<Pane*>(pane);
    p->dispersion = unit(dispersion); p->texture = unit(texture);
    p->depth = unit(depth); p->light = unit(light); p->lightX = unit(x); p->lightY = unit(y);
    return S_OK;
}
// Reports process-local DXGI video memory accounting, not GPU utilization.
API OG_QueryMemory(void* device, UINT64* usage, UINT64* budget) {
    if (!device || !usage || !budget) return E_POINTER;
    *usage = *budget = 0;
    auto d = static_cast<Device*>(device);
    ComPtr<IDXGIDevice> dxgi; TRY_HR(d->d3d.As(&dxgi));
    ComPtr<IDXGIAdapter> adapter; TRY_HR(dxgi->GetAdapter(adapter.GetAddressOf()));
    ComPtr<IDXGIAdapter3> adapter3; TRY_HR(adapter.As(&adapter3));
    DXGI_QUERY_VIDEO_MEMORY_INFO info{};
    TRY_HR(adapter3->QueryVideoMemoryInfo(0,DXGI_MEMORY_SEGMENT_GROUP_LOCAL,&info));
    *usage = info.CurrentUsage; *budget = info.Budget; return S_OK;
}

API OG_Render(void* pane, UINT w, UINT h, UINT rgb, float opacity, float radius, float gloss, float rim) {
    if (!pane || !w || !h || w > 4096 || h > 4096 || UINT64(w)*h > 8388608) return E_INVALIDARG;
    auto p = static_cast<Pane*>(pane);
    auto d = p->device;
    opacity = unit(opacity); gloss = unit(gloss); rim = unit(rim);
    radius = std::isfinite(radius) ? std::clamp(radius, 0.f, float(std::min(w,h))/2.f) : 0.f;
    bool resize = !p->surface || p->width != w || p->height != h;
    ComPtr<IDCompositionSurface> surface = p->surface;
    if (resize) TRY_HR(d->composition->CreateSurface(w, h, DXGI_FORMAT_B8G8R8A8_UNORM,
        DXGI_ALPHA_MODE_PREMULTIPLIED, surface.ReleaseAndGetAddressOf()));
    POINT offset{};
    ComPtr<IDXGISurface> dxgi;
    TRY_HR(surface->BeginDraw(nullptr, IID_PPV_ARGS(dxgi.GetAddressOf()), &offset));
    auto c = d->draw.Get();
    HRESULT hr = [&]() -> HRESULT {
        ComPtr<ID2D1Bitmap1> bitmap;
        auto props = D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_TARGET | D2D1_BITMAP_OPTIONS_CANNOT_DRAW,
            D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED), 96, 96);
        TRY_HR(c->CreateBitmapFromDxgiSurface(dxgi.Get(), &props, bitmap.GetAddressOf()));
        float r = float((rgb >> 16)&255)/255, g = float((rgb >> 8)&255)/255, b = float(rgb&255)/255;
        auto color = D2D1::ColorF(r,g,b,opacity);
        auto highlight = D2D1::ColorF(r+(1-r)*gloss*.25f,g+(1-g)*gloss*.25f,b+(1-b)*gloss*.25f,opacity);
        D2D1_GRADIENT_STOP stops[] = {{0,highlight},{.28f,D2D1::ColorF(r+(1-r)*gloss*.07f,g+(1-g)*gloss*.07f,b+(1-b)*gloss*.07f,opacity)},{1,color}};
        ComPtr<ID2D1GradientStopCollection> collection;
        auto rt = static_cast<ID2D1RenderTarget*>(c);
        TRY_HR(rt->CreateGradientStopCollection(stops,3,D2D1_GAMMA_2_2,D2D1_EXTEND_MODE_CLAMP,collection.GetAddressOf()));
        ComPtr<ID2D1LinearGradientBrush> brush;
        auto gradient = D2D1::LinearGradientBrushProperties(D2D1::Point2F(0,0),D2D1::Point2F(0,float(h)));
        TRY_HR(rt->CreateLinearGradientBrush(&gradient,nullptr,collection.Get(),brush.GetAddressOf()));
        ComPtr<ID2D1SolidColorBrush> edge;
        TRY_HR(c->CreateSolidColorBrush(D2D1::ColorF(.8f,.94f,1.f,rim*.8f*opacity),edge.GetAddressOf()));
        // Build the effects before BeginDraw, so failure cannot leave an active D2D draw.
        ComPtr<ID2D1Effect> affine, blurred, noise, displaced;
        ComPtr<ID2D1Image> optics;
        ComPtr<ID2D1RoundedRectangleGeometry> geometry;
        auto rect = D2D1::RoundedRect(D2D1::RectF(.5f,.5f,std::max(.5f,float(w)-.5f),std::max(.5f,float(h)-.5f)),radius,radius);
        if (p->backdrop) {
            ComPtr<ID2D1Factory> geometryFactory;
            c->GetFactory(geometryFactory.GetAddressOf());
            TRY_HR(geometryFactory->CreateRoundedRectangleGeometry(&rect,geometry.GetAddressOf()));
            TRY_HR(c->CreateEffect(CLSID_D2D12DAffineTransform,affine.GetAddressOf()));
            affine->SetInput(0,p->backdrop.Get());
            const auto srcSize = p->backdrop->GetSize();
            // Overscan the supplied image to keep displacement away from transparent edges.
            const float margin = p->refraction*12.f+2.f;
            const auto transform = D2D1::Matrix3x2F::Scale((w+2*margin)/srcSize.width,(h+2*margin)/srcSize.height)
                * D2D1::Matrix3x2F::Translation(-margin,-margin);
            TRY_HR(affine->SetValue(D2D1_2DAFFINETRANSFORM_PROP_TRANSFORM_MATRIX,transform));
            TRY_HR(affine->SetValue(D2D1_2DAFFINETRANSFORM_PROP_BORDER_MODE,D2D1_BORDER_MODE_HARD));
            affine->GetOutput(optics.GetAddressOf());
            if (p->blur > 0) {
                TRY_HR(c->CreateEffect(CLSID_D2D1GaussianBlur,blurred.GetAddressOf()));
                blurred->SetInput(0,optics.Get());
                TRY_HR(blurred->SetValue(D2D1_GAUSSIANBLUR_PROP_STANDARD_DEVIATION,p->blur));
                TRY_HR(blurred->SetValue(D2D1_GAUSSIANBLUR_PROP_BORDER_MODE,D2D1_BORDER_MODE_HARD));
                blurred->GetOutput(optics.ReleaseAndGetAddressOf());
            }
            if (p->refraction > 0) {
                TRY_HR(c->CreateEffect(CLSID_D2D1Turbulence,noise.GetAddressOf()));
                TRY_HR(noise->SetValue(D2D1_TURBULENCE_PROP_SIZE,D2D1_VECTOR_2F{float(w),float(h)}));
                TRY_HR(noise->SetValue(D2D1_TURBULENCE_PROP_BASE_FREQUENCY,D2D1_VECTOR_2F{.008f,.012f}));
                TRY_HR(c->CreateEffect(CLSID_D2D1DisplacementMap,displaced.GetAddressOf()));
                displaced->SetInput(0,optics.Get());
                displaced->SetInputEffect(1,noise.Get());
                TRY_HR(displaced->SetValue(D2D1_DISPLACEMENTMAP_PROP_SCALE,p->refraction*20.f));
                TRY_HR(displaced->SetValue(D2D1_DISPLACEMENTMAP_PROP_X_CHANNEL_SELECT,D2D1_CHANNEL_SELECTOR_R));
                TRY_HR(displaced->SetValue(D2D1_DISPLACEMENTMAP_PROP_Y_CHANNEL_SELECT,D2D1_CHANNEL_SELECTOR_G));
                displaced->GetOutput(optics.ReleaseAndGetAddressOf());
            }
        }
        // Low-cost optical finish. Tile generated once per device, then reused.
        ComPtr<ID2D1BitmapBrush> grainBrush;
        if (p->texture > 0 && !d->grain) {
            uint32_t pixels[32*32]; uint32_t rng=0xA8FE2371u;
            for (auto &pixel : pixels) {
                rng = rng*1664525u+1013904223u;
                const uint32_t alpha = (rng>>27)&31u;
                const uint32_t value = (rng&1u) ? alpha : 0u;
                pixel = (alpha<<24)|(value<<16)|(value<<8)|value;
            }
            auto prop = D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_NONE,
                D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM,D2D1_ALPHA_MODE_PREMULTIPLIED),96,96);
            TRY_HR(c->CreateBitmap(D2D1::SizeU(32,32),pixels,32*4,&prop,d->grain.GetAddressOf()));
        }
        if (p->texture > 0) {
            auto bp = D2D1::BitmapBrushProperties(D2D1_EXTEND_MODE_WRAP,D2D1_EXTEND_MODE_WRAP,D2D1_BITMAP_INTERPOLATION_MODE_NEAREST_NEIGHBOR);
            TRY_HR(rt->CreateBitmapBrush(d->grain.Get(),&bp,nullptr,grainBrush.GetAddressOf()));
            grainBrush->SetOpacity(p->texture*opacity);
        }
        ComPtr<ID2D1SolidColorBrush> warm,cool,shade;
        if (p->dispersion>0) {
            TRY_HR(c->CreateSolidColorBrush(D2D1::ColorF(1.f,.53f,.36f,p->dispersion*opacity*.36f),warm.GetAddressOf()));
            TRY_HR(c->CreateSolidColorBrush(D2D1::ColorF(.22f,.68f,1.f,p->dispersion*opacity*.48f),cool.GetAddressOf()));
        }
        if (p->depth>0)
            TRY_HR(c->CreateSolidColorBrush(D2D1::ColorF(0,0,0,p->depth*opacity*.32f),shade.GetAddressOf()));
        ComPtr<ID2D1RadialGradientBrush> glow;
        if (p->light>0) {
            D2D1_GRADIENT_STOP lightStops[] = {{0,D2D1::ColorF(.85f,.95f,1.f,p->light*opacity*.30f)},{1,D2D1::ColorF(1,1,1,0)}};
            ComPtr<ID2D1GradientStopCollection> lightCollection;
            TRY_HR(rt->CreateGradientStopCollection(lightStops,2,D2D1_GAMMA_2_2,D2D1_EXTEND_MODE_CLAMP,lightCollection.GetAddressOf()));
            auto radial = D2D1::RadialGradientBrushProperties(D2D1::Point2F(w*p->lightX,h*p->lightY),D2D1::Point2F(0,0),
                std::max(8.f,w*.48f),std::max(8.f,h*.65f));
            TRY_HR(rt->CreateRadialGradientBrush(&radial,nullptr,lightCollection.Get(),glow.GetAddressOf()));
        }
        c->SetTarget(bitmap.Get());
        c->BeginDraw();
        c->SetTransform(D2D1::Matrix3x2F::Translation(float(offset.x),float(offset.y)));
        // Restrict the clear to this surface's subregion inside the compositor's backing texture.
        c->PushAxisAlignedClip(D2D1::RectF(0,0,float(w),float(h)), D2D1_ANTIALIAS_MODE_ALIASED);
        c->Clear(D2D1::ColorF(0,0,0,0));
        if (optics) {
            auto layer = D2D1::LayerParameters1(D2D1::RectF(0,0,float(w),float(h)),geometry.Get());
            c->PushLayer(&layer,nullptr);
            const auto point = D2D1::Point2F(0,0);
            const auto source = D2D1::RectF(0,0,float(w),float(h));
            c->DrawImage(optics.Get(),&point,&source,D2D1_INTERPOLATION_MODE_LINEAR,D2D1_COMPOSITE_MODE_SOURCE_OVER);
            c->PopLayer();
        }
        c->FillRoundedRectangle(rect,brush.Get());
        if (grainBrush) c->FillRoundedRectangle(rect,grainBrush.Get());
        if (glow) c->FillRoundedRectangle(rect,glow.Get());
        // Approximate chromatic edge separation (not RGB-channel ray tracing).
        if (warm && cool && w>8 && h>8) {
            auto inner = D2D1::RoundedRect(D2D1::RectF(1.5f,1.5f,float(w)-1.5f,float(h)-1.5f),std::max(0.f,radius-1),std::max(0.f,radius-1));
            c->DrawRoundedRectangle(inner,warm.Get(),1.f);
            inner.rect.left+=1; inner.rect.top+=1; inner.rect.right-=1; inner.rect.bottom-=1;
            c->DrawRoundedRectangle(inner,cool.Get(),1.f);
        }
        if (shade && w>8 && h>8) {
            auto inner = D2D1::RoundedRect(D2D1::RectF(2.f,2.f,float(w)-2,float(h)-2),std::max(0.f,radius-2),std::max(0.f,radius-2));
            c->DrawRoundedRectangle(inner,shade.Get(),2.f);
        }
        if (rim>0) c->DrawRoundedRectangle(rect,edge.Get(),1.f);
        c->PopAxisAlignedClip();
        const HRESULT drawResult = c->EndDraw();
        c->SetTarget(nullptr);
        return drawResult;
    }();
    dxgi.Reset();
    HRESULT end = surface->EndDraw();
    if (FAILED(hr)) return hr;
    if (FAILED(end)) return end;
    if (resize) {
        TRY_HR(p->visual->SetContent(surface.Get()));
        p->surface = surface; p->width = w; p->height = h;
    }
    return d->composition->Commit();
}
extern "C" __declspec(dllexport) void WINAPI OG_DestroyPane(void* pane) { delete static_cast<Pane*>(pane); }
extern "C" __declspec(dllexport) void WINAPI OG_DestroyDevice(void* device) { delete static_cast<Device*>(device); }
