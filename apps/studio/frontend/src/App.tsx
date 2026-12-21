import AppRouter from "./app/AppRouter";
import { AuthProvider, StudioProvider } from "./state";
import { CanonAccessProvider } from "./state/CanonAccessContext";

export default function App() {
  return (
    <AuthProvider>
      <CanonAccessProvider>
        <StudioProvider>
          <AppRouter />
        </StudioProvider>
      </CanonAccessProvider>
    </AuthProvider>
  );
}
